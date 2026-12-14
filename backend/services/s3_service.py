import boto3
import hashlib
import hmac
import io
import os
import uuid
from typing import Optional, Tuple
from fastapi import HTTPException, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from botocore.exceptions import ClientError
from PIL import Image, ImageOps

s3_client = boto3.client(
    's3',
    aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
    aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY'),
    region_name=os.getenv('AWS_REGION')
)

BUCKET_NAME = os.getenv('AWS_BUCKET_NAME')
# Every stored image URL starts with this; the rest is the object's key.
BUCKET_URL_PREFIX = f"https://{BUCKET_NAME}.s3.amazonaws.com/"

# The client compresses to 2 MB at most; this leaves room for the larger PNG that
# background removal hands back.
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
# Checked from the header, before any decoding. A small file can claim a huge
# canvas, and it is the canvas that costs memory.
MAX_IMAGE_PIXELS = 25_000_000

# Pillow format -> (extension, content type). SVG is left out on purpose: it can
# carry scripts.
IMAGE_FORMATS = {
    'JPEG': ('jpg', 'image/jpeg'),
    'PNG': ('png', 'image/png'),
    'WEBP': ('webp', 'image/webp'),
    'GIF': ('gif', 'image/gif'),
}

# 'image/jpg' is not a real type, but older uploads stored whatever the client sent.
SERVABLE_CONTENT_TYPES = {content_type for _, content_type in IMAGE_FORMATS.values()} | {'image/jpg'}

async def read_image_upload(file: UploadFile) -> Tuple[bytes, str]:
    """
    Return the upload's bytes and its real Pillow format. The filename and content
    type both come from the client, so neither is trusted; the format is read from
    the bytes themselves.
    """
    content = await file.read(MAX_UPLOAD_BYTES + 1)

    if not content:
        raise HTTPException(status_code=400, detail='Image file is empty')

    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail='Image is too large')

    try:
        with Image.open(io.BytesIO(content), formats=tuple(IMAGE_FORMATS)) as image:
            image_format = image.format
            width, height = image.size
            image.verify()
    except Exception:
        raise HTTPException(status_code=400, detail='File must be a JPEG, PNG, WebP or GIF image')

    if width * height > MAX_IMAGE_PIXELS:
        raise HTTPException(status_code=413, detail='Image dimensions are too large')

    return content, image_format

async def upload_file_to_s3(file: UploadFile, folder: str = '', small_copy: bool = False) -> str:
    """
    Upload an image to S3 and return the URL.

    small_copy also stores a small version beside it, for item photos: rows and
    grids show them at 40-250px, so sending the full photo wastes most of the
    bytes. See design/backend/improving-performance.md.
    """
    file_content, image_format = await read_image_upload(file)
    extension, content_type = IMAGE_FORMATS[image_format]

    # Create S3 path with optional folder
    unique_filename = f"{uuid.uuid4().hex}.{extension}"
    s3_path = f"{folder}/{unique_filename}" if folder else unique_filename

    try:
        # boto3 blocks, so it runs on a worker thread rather than the event loop
        await run_in_threadpool(
            s3_client.put_object,
            Bucket=BUCKET_NAME,
            Key=s3_path,
            Body=file_content,
            ContentType=content_type
        )
    except ClientError as e:
        raise Exception(f"AWS S3 error: {str(e)}")

    if small_copy:
        await run_in_threadpool(store_small_image, s3_path, file_content)

    # Generate URL
    url = f"{BUCKET_URL_PREFIX}{s3_path}"
    return url

# Small copies ----------------------------------------------------------------

# Longest side of the small copy. The largest tile is about 250 CSS pixels, so
# this stays sharp on a 2x screen.
SMALL_IMAGE_SIDE = 512
SMALL_IMAGE_QUALITY = 80

def s3_key(url: str) -> str:
    """The object key of a URL stored for an image in this bucket."""
    if not url.startswith(BUCKET_URL_PREFIX):
        raise ValueError('Not an image in this bucket')
    return url[len(BUCKET_URL_PREFIX):]

def small_key(key: str) -> str:
    """
    Where the small copy of `key` lives. Derived from the original's key rather
    than stored in the database, so no migration is needed and an image without
    one simply falls back to the original.
    """
    stem = key.rsplit('.', 1)[0]
    return f"small/{stem}.webp"

def make_small_image(content: bytes) -> bytes:
    """A WebP no larger than SMALL_IMAGE_SIDE on either side."""
    with Image.open(io.BytesIO(content), formats=tuple(IMAGE_FORMATS)) as image:
        if image.width * image.height > MAX_IMAGE_PIXELS:
            raise ValueError('Image dimensions are too large')
        # Lets a JPEG decode at a fraction of its size, which is most of the cost
        image.draft('RGB', (SMALL_IMAGE_SIDE, SMALL_IMAGE_SIDE))
        # Older uploads may rely on EXIF to stand the right way up; the copy
        # drops EXIF, so turn the pixels instead
        small = ImageOps.exif_transpose(image)
        has_alpha = small.mode in ('RGBA', 'LA', 'PA') or (
            small.mode == 'P' and 'transparency' in small.info
        )
        small = small.convert('RGBA' if has_alpha else 'RGB')
        small.thumbnail((SMALL_IMAGE_SIDE, SMALL_IMAGE_SIDE), Image.Resampling.LANCZOS)

        output = io.BytesIO()
        small.save(output, format='WEBP', quality=SMALL_IMAGE_QUALITY, method=4)
        return output.getvalue()

def store_small_image(key: str, content: bytes) -> bool:
    """
    Make and store the small copy of an image already in the bucket. Never
    raises: without a small copy the full image is served instead, so a failure
    here must not fail the upload.
    """
    try:
        s3_client.put_object(
            Bucket=BUCKET_NAME,
            Key=small_key(key),
            Body=make_small_image(content),
            ContentType='image/webp'
        )
        return True
    except Exception as e:
        print(f"Could not store small image for {key}: {str(e)}")
        return False

# A URL carrying ?t= never changes what it points at: a new photo is stored
# under a new key, and the token is derived from that key, so the URL changes
# with it. The browser can keep it for a year and never re-check (immutable).
# One without a token, such as a profile picture, keeps its URL across uploads
# and must be re-checked sooner.
VERSIONED_IMAGE_MAX_AGE = 365 * 24 * 60 * 60
UNVERSIONED_IMAGE_MAX_AGE = 5 * 60

def image_response(s3_object: dict, versioned: bool = False) -> Response:
    """
    Turn an S3 get_object result into a response. Objects uploaded before
    validation existed can hold anything, so a stored type that is not an image is
    never echoed back: an HTML file served as text/html would run on the API's
    domain.
    """
    content_type = s3_object.get('ContentType', 'image/jpeg')
    if content_type not in SERVABLE_CONTENT_TYPES:
        content_type = 'application/octet-stream'

    return Response(
        content=s3_object['Body'].read(),
        media_type=content_type,
        headers={
            'X-Content-Type-Options': 'nosniff',
            # private: a private list's photo must not sit in a shared cache
            'Cache-Control': (
                f'private, max-age={VERSIONED_IMAGE_MAX_AGE}, immutable' if versioned
                else f'private, max-age={UNVERSIONED_IMAGE_MAX_AGE}'
            ),
        }
    )

def image_token(url: Optional[str]) -> Optional[str]:
    """
    Proof that the API already showed this image to the caller. The image routes
    are loaded by plain <img> tags, which cannot send the login header, so a
    private list's images are served only to a request carrying this. It is
    derived from the stored URL, so replacing an image changes the token.
    """
    if not url:
        return None
    return hmac.new(
        os.getenv('JWT_SECRET', '').encode('utf-8'),
        f'image:{url}'.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()[:32]

def image_token_matches(url: Optional[str], token: Optional[str]) -> bool:
    expected = image_token(url)
    return bool(expected and token) and hmac.compare_digest(expected, token)

def copy_file_in_s3(url: str, folder: str = '') -> str:
    """
    Copy an already-stored image to a new key and return the new URL.

    A copied item gets its own file rather than sharing the original's, because
    deleting an item deletes its image - a shared file would vanish from the
    other item too. The copy happens inside S3, so the bytes never pass through
    the API. Its small copy comes along when there is one.
    """
    source_key = s3_key(url)
    extension = source_key.rsplit('.', 1)[-1] if '.' in source_key else 'png'
    unique_filename = f"{uuid.uuid4().hex}.{extension}"
    new_key = f"{folder}/{unique_filename}" if folder else unique_filename

    try:
        s3_client.copy_object(
            Bucket=BUCKET_NAME,
            Key=new_key,
            CopySource={'Bucket': BUCKET_NAME, 'Key': source_key},
        )
    except ClientError as e:
        raise Exception(f"AWS S3 error: {str(e)}")

    try:
        s3_client.copy_object(
            Bucket=BUCKET_NAME,
            Key=small_key(new_key),
            CopySource={'Bucket': BUCKET_NAME, 'Key': small_key(source_key)},
        )
    except ClientError:
        # The original has no small copy yet; the copy falls back the same way
        pass

    return f"{BUCKET_URL_PREFIX}{new_key}"

def delete_file_from_s3(url: str) -> bool:
    """
    Delete a file from S3 using its URL, and its small copy if it has one.
    S3 answers a delete of a missing key with success, so images that never had
    a small copy need no special case.
    """
    try:
        key = s3_key(url)
        s3_client.delete_object(Bucket=BUCKET_NAME, Key=key)
        s3_client.delete_object(Bucket=BUCKET_NAME, Key=small_key(key))
        return True
    except Exception:
        return False
