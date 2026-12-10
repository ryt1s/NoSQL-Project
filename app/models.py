from datetime import datetime, timezone
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator

class UserCreate(BaseModel):
    name: str
    email: str
    password: str
    age: int
    height_cm: float

class Exercise(BaseModel):
    name: str
    category: str
    muscle_group: str
    description: str

class WorkoutSet(BaseModel):
    reps: int = Field(..., gt=0, le=500)
    weight_kg: float = Field(..., ge=0)

class WorkoutExercise(BaseModel):
    exercise_id: str = Field(..., min_length=1)
    exercise_name: str = Field(..., min_length=1)
    sets: List[WorkoutSet] = Field(..., min_length=1)

    @field_validator("exercise_id", "exercise_name")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Laukas negali būti tuščias")
        return v.strip()
    
class WorkoutCreate(BaseModel):
    title: str = Field(..., min_length=1)
    duration_min: int = Field(..., gt=0, le=600)
    date: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    exercises: List[WorkoutExercise]

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Pavadinimas negali būti tuščias")
        return v.strip()

class FoodItem(BaseModel):
    name: str
    calories_per_100g: float
    protein_per_100g: float
    carbs_per_100g: float
    fat_per_100g: float

class MealLogCreate(BaseModel):
    food_id: str
    food_name: str
    grams: float
    calories: float
    meal_type: str
    date: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class WeightLogCreate(BaseModel):
    weight_kg: float = Field(..., gt=0, le=300)
    date: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("date")
    @classmethod
    def date_not_in_future(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        if v > datetime.now(timezone.utc):
            raise ValueError("Data negali būti ateityje")
        return v

class GoalCreate(BaseModel):
    goal_type: str
    target_value: float
    deadline: Optional[datetime] = None