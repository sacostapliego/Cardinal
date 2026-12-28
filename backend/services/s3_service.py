import boto3
import hashlib
import hmac
import io
import os
import uuid
from typing import Literal, Optional, Tuple
from fastapi import HTTPException, Request, Response, UploadFile
from botocore.config import Config
from botocore.exceptions import ClientError
from PIL import Image, ImageOps

s3_client = boto3.client(
    's3',
    aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
    aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY'),
    region_name=os.getenv('AWS_REGION'),
    # A page of images loads in parallel, one per worker thread. The default is 10.
    config=Config(max_pool_connections=40)
)

BUCKET_NAME = os.getenv('AWS_BUCKET_NAME')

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

def read_image_upload(file: UploadFile) -> Tuple[bytes, str]:
    """
    Return the upload's bytes and its real Pillow format. The filename and content
    type both come from the client, so neither is trusted; the format is read from
    the bytes themselves.
    """
    content = file.file.read(MAX_UPLOAD_BYTES + 1)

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

# ?size=small on the image routes. Wide enough for a grid tile on a phone, where
# one point is three pixels.
ImageSize = Literal['small']
SMALL_SIDE = 600

def upload_file_to_s3(file: UploadFile, folder: str = '') -> str:
    """
    Upload an image to S3 and return the URL. Waits on the network, so only call it
    from a plain `def` route: in an `async def` one, every other request waits too.
    """
    file_content, image_format = read_image_upload(file)
    extension, content_type = IMAGE_FORMATS[image_format]

    # Create S3 path with optional folder
    unique_filename = f"{uuid.uuid4().hex}.{extension}"
    s3_path = f"{folder}/{unique_filename}" if folder else unique_filename

    try:
        # Upload to S3
        s3_client.put_object(
            Bucket=BUCKET_NAME,
            Key=s3_path,
            Body=file_content,
            ContentType=content_type
        )
    except ClientError as e:
        raise Exception(f"AWS S3 error: {str(e)}")

    # Generate URL
    url = f"https://{BUCKET_NAME}.s3.amazonaws.com/{s3_path}"
    return url

def image_response(s3_object: dict, headers: Optional[dict] = None) -> Response:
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
        headers={**(headers or {}), 'X-Content-Type-Options': 'nosniff'}
    )

def serve_image(
    request: Request, url: str, size: Optional[ImageSize] = None, token: Optional[str] = None
) -> Response:
    """
    The answer to an image request, once the route has decided it is allowed.

    With a valid token the link changes whenever the image does, so the browser
    keeps it and never asks again. Without one the link stays the same, so the
    browser asks every time, but an unchanged image is a 304 with no body and no
    trip to S3.
    """
    etag = '"' + hashlib.sha256(f'{size}:{url}'.encode('utf-8')).hexdigest()[:32] + '"'
    headers = {
        'ETag': etag,
        # private: only the viewer's browser keeps it, not a shared proxy
        'Cache-Control': (
            'private, max-age=31536000, immutable' if image_token_matches(url, token)
            else 'private, no-cache'
        ),
        # An <img> load has no CORS headers. Without this the browser could hand
        # that copy to the item form's fetch() of the same URL, which would fail.
        'Vary': 'Origin',
    }
    if etag in request.headers.get('if-none-match', ''):
        return Response(status_code=304, headers=headers)

    try:
        key = _key_from_url(url)
        s3_object = _small_object(key) if size == 'small' else _get_object(key)
        return image_response(s3_object, headers)
    except Exception as e:
        print(f"Error retrieving image: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to retrieve image")

def _key_from_url(url: str) -> str:
    # Format: https://bucket-name.s3.amazonaws.com/wishlist_images/image-id.jpg
    return url.split(f"https://{BUCKET_NAME}.s3.amazonaws.com/")[1]

def _get_object(key: str) -> dict:
    return s3_client.get_object(Bucket=BUCKET_NAME, Key=key)

def _small_key(key: str) -> str:
    """Beside the original, so the same bucket permissions cover it."""
    return f'{key}.small.webp'

def _small_object(key: str) -> dict:
    """
    The small copy of an image, made the first time somebody asks for it. That way
    images uploaded before small copies existed need no migration.
    """
    try:
        return _get_object(_small_key(key))
    except ClientError:
        pass  # not made yet; S3 says 'access denied' or 'no such key' by permission

    original = _get_object(key)
    content = original['Body'].read()
    small = shrink_image(content)
    if small is None:
        return {**original, 'Body': io.BytesIO(content)}

    try:
        s3_client.put_object(
            Bucket=BUCKET_NAME, Key=_small_key(key), Body=small, ContentType='image/webp'
        )
    except ClientError as e:
        # Still worth sending; it is just made again next time
        print(f"Could not save a small image: {str(e)}")
    return {'ContentType': 'image/webp', 'Body': io.BytesIO(small)}

def shrink_image(content: bytes) -> Optional[bytes]:
    """A WebP no larger than SMALL_SIDE, or None if the original should be used."""
    try:
        with Image.open(io.BytesIO(content), formats=tuple(IMAGE_FORMATS)) as image:
            # A GIF may be animated, and this would keep only its first frame
            if image.format == 'GIF' or image.width * image.height > MAX_IMAGE_PIXELS:
                return None
            # Lets a big JPEG be read at a fraction of its size
            image.draft('RGB', (SMALL_SIDE * 2, SMALL_SIDE * 2))
            # Phones store rotation as a note, which WebP output would lose
            image = ImageOps.exif_transpose(image)
            image = image.convert('RGBA' if image.has_transparency_data else 'RGB')
            image.thumbnail((SMALL_SIDE, SMALL_SIDE))
            buffer = io.BytesIO()
            image.save(buffer, 'WEBP', quality=80)
    except Exception as e:
        print(f"Could not shrink an image: {str(e)}")
        return None

    small = buffer.getvalue()
    return small if len(small) < len(content) else None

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

def delete_file_from_s3(url: str) -> bool:
    """
    Delete a file from S3 using its URL, along with its small copy
    """
    try:
        key = _key_from_url(url)
        # Deleting a key that does not exist is not an error in S3
        for k in (key, _small_key(key)):
            s3_client.delete_object(Bucket=BUCKET_NAME, Key=k)
        return True
    except Exception:
        return False
