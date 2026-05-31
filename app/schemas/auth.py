from pydantic import BaseModel, EmailStr


class OAuthLoginResponse(BaseModel):
    authorization_url: str
    state: str


class OAuthCallbackRequest(BaseModel):
    code: str
    state: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_email: EmailStr


class LogoutResponse(BaseModel):
    message: str
