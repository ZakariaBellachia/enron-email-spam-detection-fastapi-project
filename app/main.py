import random
from matplotlib.pylab import randint
from app.utils import load_data_json
from fastapi import HTTPException,FastAPI,Query,Path
from fastapi.responses import JSONResponse
from pydantic import BaseModel,Field ,UUID4 , validator,field_validator
from typing import Annotated,Optional,Literal,List
import json
from app.model_utils import predict_email
import logging
import unicodedata
from contextlib import asynccontextmanager
import os
from fastapi import Response

# Add at top of file
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
# Global cache
EMAIL_CACHE = []

# Helper: Generate unique numeric ID
def generate_unique_id(existing_ids, min_id=0, max_id=99999999):
    """Generate a numeric ID that does not exist in `existing_ids`."""
    while True:
        new_id = random.randint(min_id, max_id)
        if new_id not in existing_ids:
            return new_id
        
@asynccontextmanager
async def lifespan(app: FastAPI):
    global EMAIL_CACHE
    EMAIL_CACHE = load_data_json()
    logger.info(f"✅ Loaded {len(EMAIL_CACHE)} emails into cache")
    yield
    logger.info("🔻 Shutting down...")
app = FastAPI(lifespan=lifespan)

def save_data(data):
    json_path = os.path.join("data", "enron_spam_data.json")
    # Convert dict back to list for saving
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.flush()
    return data

# home page
@app.get("/")
def home():
    return {"message":"welcome to our email spam detector website"}

# about page 
@app.get("/about")
def about():
    return {"message": "this is an email spam detector website"}

# creating our pydantic object data:
class Emails_data(BaseModel):
    Subject: Annotated[str,Field(...,description="copy your email subject for that")]
    Message: Annotated[str,Field(...,description="the content of your email")]
    date : Annotated[str,Field(...,description="the date of your message")]
    classification: Annotated[Optional[Literal["spam","ham"]],Field(default=None,description="Spam or ham classification")]
    MessageID:   Annotated[Optional[int], Field(default=None)]  # will auto-generate if missing
    # Validator ensures any input becomes string
    @validator("Subject", "Message", pre=True)
    def ensure_string(cls, v):
        if v is None:
            return ""
        return str(v)
    @field_validator("Message", mode="before")
    def normalize_text(text):
        if text is None:
            return ""
         # Normalize unicode (curly quotes → straight, etc.)
        text = unicodedata.normalize("NFKC", str(text))
        # Keep printable characters + \n and \t only
        text = "".join(ch for ch in text if ch >= " " or ch in "\n\t")
        return text

@app.post("/predict")
def predict_email_endpoint(email: Emails_data):
    global EMAIL_CACHE

    # Auto-generate unique MessageID
    existing_ids = {e.get("MessageID", 0) for e in EMAIL_CACHE}
    if email.MessageID is None:
        email.MessageID = max(existing_ids, default=0) + 1
    if email.MessageID in existing_ids:
        raise HTTPException(status_code=400, detail="MessageID already exists")

    # Predict email (your model)
    prediction = predict_email(email.Message)  # your TF-IDF + NB
    email.classification = prediction

    # Save email
    EMAIL_CACHE.append({
        "MessageID": email.MessageID,
        "Subject": email.Subject,
        "Message": email.Message,
        "classification": email.classification,
        "date": email.date
    })

    return JSONResponse(
        status_code=200,
        content={
            "message": f"Your email is a {email.classification}",
            "MessageID": email.MessageID
        }
    )
@app.api_route("/health", methods=["GET", "HEAD"])
def health():
    return {"status": "ok", "model_loaded": True}
