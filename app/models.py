from datetime import datetime, timezone
from typing import List, Optional, Literal
from pydantic import BaseModel, Field, field_validator, model_validator
import re
import unicodedata

class UserCreate(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=40)
    last_name: str = Field(..., min_length=1, max_length=40)
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=6, max_length=72)

    @field_validator("first_name", "last_name")
    @classmethod
    def valid_name_part(cls, v: str) -> str:
        name_part = " ".join(unicodedata.normalize("NFC", v).split())
        if not re.fullmatch(r"[^\W\d_]+(?:[ '\u2019-][^\W\d_]+)*", name_part):
            raise ValueError("Vardą ir pavardę gali sudaryti raidės, tarpai, brūkšniai ir apostrofai")
        return name_part

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    @model_validator(mode="after")
    def full_name_within_limit(self) -> "UserCreate":
        if len(self.full_name) > 80:
            raise ValueError("Vardas ir pavardė kartu negali viršyti 80 simbolių")
        return self

    @field_validator("email")
    @classmethod
    def valid_email(cls, v: str) -> str:
        v = v.strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", v):
            raise ValueError("Netinkamas el. pašto formatas")
        return v

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Slaptažodis negali viršyti 72 UTF-8 baitų")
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
    reps: float = Field(..., gt=0, le=50, allow_inf_nan=False)
    weight_kg: float = Field(..., ge=0, le=500, allow_inf_nan=False)

    @field_validator("reps")
    @classmethod
    def reps_max_one_decimal(cls, v: float) -> float:
        if round(v, 1) != v:
            raise ValueError("Pakartojimai gali turėti ne daugiau kaip 1 skaitmenį po kablelio")
        return v

    @field_validator("weight_kg")
    @classmethod
    def weight_max_two_decimals(cls, v: float) -> float:
        if round(v, 2) != v:
            raise ValueError("Svoris gali turėti ne daugiau kaip 2 skaitmenis po kablelio")
        return v

class WorkoutExercise(BaseModel):
    exercise_id: str = Field(..., min_length=1)
    exercise_name: str = Field(..., min_length=1)
    muscle_group: Optional[str] = None
    sets: List[WorkoutSet] = Field(..., min_length=1, max_length=10)

    @field_validator("exercise_id", "exercise_name")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Laukas negali būti tuščias")
        return v.strip()
    
class WorkoutCreate(BaseModel):
    title: str = Field(..., min_length=1)
    duration_min: float = Field(..., gt=0, le=300, allow_inf_nan=False)
    date: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    exercises: List[WorkoutExercise]

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Pavadinimas negali būti tuščias")
        return v.strip()

    @field_validator("duration_min", mode="before")
    @classmethod
    def accept_decimal_comma(cls, v):
        if isinstance(v, str) and v.count(",") == 1 and "." not in v:
            return v.replace(",", ".")
        return v

    @field_validator("duration_min")
    @classmethod
    def duration_max_two_decimals(cls, v: float) -> float:
        if round(v, 2) != v:
            raise ValueError("Trukmė gali turėti ne daugiau kaip 2 skaitmenis po kablelio")
        return v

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

    @model_validator(mode="after")
    def weight_target_in_range(self) -> "GoalCreate":
        if self.goal_type == "weight" and not 20 <= self.target_value <= 300:
            raise ValueError("Tikslinis svoris turi būti 20–300 kg")
        return self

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
    price_eur: float = Field(..., ge=0, le=10000, allow_inf_nan=False)

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Narystės pavadinimas negali būti tuščias")
        return v.strip()


class MembershipPricesUpdate(BaseModel):
    monthly_price_eur: float = Field(..., ge=0, le=10000, allow_inf_nan=False)
    annual_price_eur: float = Field(..., ge=0, le=10000, allow_inf_nan=False)

    @field_validator("monthly_price_eur", "annual_price_eur")
    @classmethod
    def price_has_max_two_decimals(cls, v: float) -> float:
        if round(v, 2) != v:
            raise ValueError("Kaina gali turėti ne daugiau kaip 2 skaitmenis po kablelio")
        return v


class GymCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    city: str = Field(..., min_length=1, max_length=60)
    address: str = Field(..., min_length=1, max_length=200)
    opening_hours: str = Field(default="06:00-22:00", min_length=1, max_length=50)
    equipment: List[str] = Field(default_factory=list, max_length=30)
    membership_types: List[MembershipType] = Field(default_factory=list, max_length=10)

    @field_validator("name", "city", "address")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Laukas negali būti tuščias")
        return v.strip()

    @field_validator("opening_hours")
    @classmethod
    def opening_hours_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Darbo laikas negali būti tuščias")
        return v.strip()

    @field_validator("equipment")
    @classmethod
    def valid_equipment(cls, values: List[str]) -> List[str]:
        cleaned = [item.strip() for item in values]
        if any(not item or len(item) > 50 for item in cleaned):
            raise ValueError("Įrangos pavadinimas negali būti tuščias arba ilgesnis nei 50 simbolių")
        return list(dict.fromkeys(cleaned))

class ClassCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=100)
    starts_at: datetime
    capacity: int = Field(..., gt=0, le=200, strict=True)
    trainer: str = Field(default="", max_length=100)

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Treniruotės pavadinimas negali būti tuščias")
        return v.strip()

    @field_validator("trainer")
    @classmethod
    def trainer_trimmed(cls, v: str) -> str:
        return v.strip()

    @field_validator("starts_at")
    @classmethod
    def starts_in_future(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        if v <= datetime.now(timezone.utc):
            raise ValueError("Treniruotės pradžios laikas turi būti ateityje")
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
