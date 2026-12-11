from datetime import datetime, timezone
from typing import List, Optional, Literal
from pydantic import BaseModel, Field, field_validator, model_validator
import re

class UserCreate(BaseModel):
    name: str = Field(..., min_length=1)
    email: str = Field(..., min_length=5)
    password: str = Field(..., min_length=6)

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Vardas negali būti tuščias")
        return v.strip()

    @field_validator("email")
    @classmethod
    def valid_email(cls, v: str) -> str:
        v = v.strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", v):
            raise ValueError("Netinkamas el. pašto formatas")
        return v

class Exercise(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    category: str = Field(..., min_length=1, max_length=50)
    muscle_group: str = Field(..., min_length=1, max_length=100)
    description: str = Field(..., min_length=1, max_length=500)

    @field_validator("name", "category", "muscle_group", "description")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Laukas negali būti tuščias")
        return v.strip()

class WorkoutSet(BaseModel):
    reps: int = Field(..., gt=0, le=500)
    weight_kg: float = Field(..., ge=0, le=1000)

class WorkoutExercise(BaseModel):
    exercise_id: str = Field(..., min_length=1)
    exercise_name: str = Field(..., min_length=1)
    muscle_group: Optional[str] = None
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

    @field_validator("date")
    @classmethod
    def date_not_in_future(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        if v > datetime.now(timezone.utc):
            raise ValueError("Data negali būti ateityje")
        return v

class FoodItem(BaseModel):
    name: str = Field(..., min_length=1)
    calories_per_100g: float = Field(..., ge=0, le=900)
    protein_per_100g: float = Field(..., ge=0, le=100)
    carbs_per_100g: float = Field(..., ge=0, le=100)
    fat_per_100g: float = Field(..., ge=0, le=100)

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Pavadinimas negali būti tuščias")
        return v.strip()

    @model_validator(mode="after")
    def macros_within_100g(self):
        if self.protein_per_100g + self.carbs_per_100g + self.fat_per_100g > 100:
            raise ValueError("Baltymų, angliavandenių ir riebalų suma negali viršyti 100 g")
        return self

class MealLogCreate(BaseModel):
    food_id: str = Field(..., min_length=1)
    food_name: str = Field(..., min_length=1)
    grams: float = Field(..., gt=0, le=5000)
    calories: float = Field(..., ge=0)
    meal_type: Literal["Pusryčiai", "Pietūs", "Vakarienė", "Užkandis"]
    date: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("food_id", "food_name")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Laukas negali būti tuščias")
        return v.strip()

    @field_validator("date")
    @classmethod
    def date_not_in_future(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        if v > datetime.now(timezone.utc):
            raise ValueError("Data negali būti ateityje")
        return v

class WeightLogCreate(BaseModel):
    weight_kg: float = Field(..., ge=20, le=300)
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
    goal_type: Literal["weight", "workouts_per_week", "daily_calories"]
    target_value: float = Field(..., gt=0)
    deadline: Optional[datetime] = None

    @field_validator("deadline")
    @classmethod
    def deadline_not_in_past(cls, v: Optional[datetime]) -> Optional[datetime]:
        if v is None:
            return v
        if v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        if v < datetime.now(timezone.utc):
            raise ValueError("Terminas negali būti praeityje")
        return v

# ---------- Socialinė dalis, sporto klubai, grupinės treniruotės ----------

class CommentCreate(BaseModel):
    text: str = Field(..., min_length=1, max_length=500)

    @field_validator("text")
    @classmethod
    def text_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Komentaras negali būti tuščias")
        return v.strip()


class MembershipType(BaseModel):
    name: str = Field(..., min_length=1, max_length=50)
    price_eur: float = Field(..., ge=0, le=10000)


class GymCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    city: str = Field(..., min_length=1, max_length=60)
    address: str = Field(..., min_length=1, max_length=200)
    opening_hours: str = Field(default="06:00-22:00", max_length=50)
    equipment: List[str] = []
    membership_types: List[MembershipType] = []

    @field_validator("name", "city", "address")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Laukas negali būti tuščias")
        return v.strip()


class ClassCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=100)
    starts_at: datetime
    capacity: int = Field(..., gt=0, le=200)
    trainer: str = Field(default="", max_length=100)

    @field_validator("starts_at")
    @classmethod
    def starts_in_future(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        if v < datetime.now(timezone.utc):
            raise ValueError("Treniruotė negali prasidėti praeityje")
        return v


class PostCreate(BaseModel):
    text: str = Field(..., min_length=1, max_length=1000)
    workout_id: Optional[str] = None

    @field_validator("text")
    @classmethod
    def post_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Įrašas negali būti tuščias")
        return v.strip()
