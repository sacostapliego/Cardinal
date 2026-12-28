"""
THINGS NEEDED FROM INDEX
"""

""" 
TODO
1. More error handling, with try and except
2. Security Headers
"""


import os

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from middleware.body_limit import BodySizeLimitMiddleware
from routes import items, users, auth, wishlists, relationships, guest_sessions, contributions
from services.s3_service import MAX_UPLOAD_BYTES

app = FastAPI(
    title='Wishlist API',
    openapi_url='/openapi.json',)

# Request size. Added before CORS so CORS stays outermost, otherwise the browser
# sees a blocked request instead of the 413. The extra megabyte covers the form
# fields sent alongside an image.
app.add_middleware(BodySizeLimitMiddleware, max_bytes=MAX_UPLOAD_BYTES + 1024 * 1024)

# CORS

# Only for running the API locally. Render sets RENDER on everything it hosts, so
# the live API does not accept pages served from somebody's own machine.
LOCAL_ORIGINS = [] if os.getenv('RENDER') else [
    'http://localhost:3000',                        # Local development
    'http://localhost:8000',
    'http://localhost:8081',
    'http://localhost:5173',                        # Vite dev server
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        *LOCAL_ORIGINS,
        'https://cardinal-wishlist.onrender.com',       # Production frontend
        'https://cardinalwishlist.vercel.app',         # Production frontend
        'https://cardinal-wishlist-api.onrender.com',   # Production API
        
    ],
    allow_credentials=True,
    allow_methods=['GET','POST','PUT','PATCH','DELETE','OPTIONS', 'HEAD'],
    allow_headers=[
        'Authorization',
        'Content-Type',
        'Accept',
        'Origin',
        'X-Requested-With',
        'X-CSRF-Token',
        'X-Guest-Token'
    ],
)

@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    """
    FastAPI's usual 422, with two changes. `detail` is one sentence, like every
    other error here, because the site shows it to people; the full list is in
    `errors`. And the rejected value is left out: JSON cannot hold infinity, so
    repeating one back turned the 422 into a 500, and it may be a password.
    """
    errors = [{k: v for k, v in error.items() if k != 'input'} for error in exc.errors()]
    return JSONResponse(
        status_code=422,
        content={'detail': _in_words(errors[0]), 'errors': jsonable_encoder(errors)}
    )

def _in_words(error: dict) -> str:
    """'String should have at most 500 characters' -> 'Name should have at most ...'"""
    field = str(error['loc'][-1]).replace('_', ' ').capitalize()
    start, _, rest = error['msg'].partition(' ')
    return f'{field} {rest}' if start in ('String', 'Input') else f"{field}: {error['msg']}"

# routes
app.include_router(items.router)
app.include_router(users.router)
app.include_router(auth.router)
app.include_router(wishlists.router)
app.include_router(relationships.router)
app.include_router(guest_sessions.router)
app.include_router(contributions.router)

@app.get('/')
def read_root():
    return {'Wish': 'List'}