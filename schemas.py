from pydantic import BaseModel, Field

class TelegramAuthIn(BaseModel):
    init_data: str

class DevAuthIn(BaseModel):
    username: str = "Local Player"

class QuizAnswerIn(BaseModel):
    challenge_id: str
    answer: str = Field(min_length=1, max_length=100)

class SnakeResultIn(BaseModel):
    score: int = Field(ge=0, le=10000)
