from pydantic_settings import BaseSettings
from pydantic import Field

class Settings(BaseSettings):
    mistral_api_key: str = Field(env="MISTRAL_API_KEY")
    base_url: str = Field("https://se-payment-verification-api.service.external.usea2.aws.prodigaltech.com")
    max_verification_retries: int =  10 # 3
    max_payment_retries: int = 10  # 2 
    max_account_lookup_retries: int = 10 # 2
    llm_model: str = "mistral-large-latest"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"

settings = Settings()