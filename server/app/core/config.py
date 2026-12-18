from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    DATABASE_URL: str
    JWT_SECRET: str = "dev-secret" 
    LLM_API_KEY: str = ""         
    LLM_BASE_URL: str = "https://api.deepseek.com"
    LLM_MODEL: str = "deepseek-chat"
    BOOKING_INTENT_MODE: str = "legacy"          # legacy | shadow | local
    BOOKING_INTENT_URL: str = "http://127.0.0.1:8101"
    BOOKING_INTENT_TIMEOUT: float = 2.0

    model_config = SettingsConfigDict(
        env_file=".env",   
        extra="ignore",    
    )

settings = Settings()