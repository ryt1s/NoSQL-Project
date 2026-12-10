from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field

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
    reps: int
    weight_kg: float

class WorkoutExercise(BaseModel):
    exercise_id: str
    exercise_name: str
    sets: List[WorkoutSet]

class WorkoutCreate(BaseModel):
    title: str
    duration_min: int
    date: datetime = Field(default_factory=datetime.utcnow)
    exercises: List[WorkoutExercise]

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
    date: datetime = Field(default_factory=datetime.utcnow)

class WeightLogCreate(BaseModel):
    weight_kg: float
    date: datetime = Field(default_factory=datetime.utcnow)

class GoalCreate(BaseModel):
    goal_type: str
    target_value: float
    deadline: Optional[datetime] = None