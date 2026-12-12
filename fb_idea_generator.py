import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Literal, Optional

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

EAT_TZ = timezone(timedelta(hours=3))
DEFAULT_HISTORY_PATH = "history.json"


class CarouselSlide(BaseModel):
    slide_number: int
    slide_type: Literal["cover", "content", "code_tip", "summary_cta"]
    badge_text: str
    headline: str = Field(description="Short title, ideally 10 words or fewer")
    body_points: List[str] = Field(
        description="Two to four concise, scannable points",
        min_length=2,
        max_length=4,
    )
    pro_tip_or_code: Optional[str] = None


class CarouselPost(BaseModel):
    day_of_week: str
    pillar: str
    caption: str
    first_comment: str
    slides: List[CarouselSlide] = Field(
        description="Five or six slides: cover, content, summary",
        min_length=5,
        max_length=6,
    )


class ReelScene(BaseModel):
    scene_number: int
    duration_seconds: int
    voiceover_text: str
    on_screen_text: str = Field(description="Short bold card heading")
    visual_prompt: str = Field(description="One concise fact, requirement, or visual detail for the card")
    entity_name: Optional[str] = Field(
        default=None,
        description="Platform/tool name or workflow label shown in the card badge",
    )
    pay_or_impact: Optional[str] = Field(
        default=None,
        description="Verified pay range or practical impact; state 'Varies' rather than guessing",
    )
    requirement: Optional[str] = Field(
        default=None,
        description="Specific entry requirement or one concrete action",
    )
    difficulty: Optional[str] = Field(
        default=None,
        description="Beginner, intermediate, or advanced; do not overstate ease",
    )


class ReelPost(BaseModel):
    day_of_week: str
    pillar: str
    hook_title: str
    caption: str
    first_comment: str
    total_duration_seconds: int = Field(ge=3, le=90)
    scenes: List[ReelScene] = Field(
        description="Three or four short scenes",
        min_length=3,
        max_length=4,
    )


DAILY_SCHEDULE = [
    {
        "day": "Monday",
        "hour_eat": 19,
        "format": "carousel",
        "pillar": "AI Updates, Made Useful",
        "brief": (
            "Pick one verified AI product or model update reported in the last seven "
            "days. Explain what changed and one useful implication for everyday users."
        ),
    },
    {
        "day": "Tuesday",
        "hour_eat": 19,
        "format": "reel",
        "pillar": "Apps & Features People Miss",
        "brief": (
            "Explain one recent app, platform, or consumer-software update in a "
            "15-25 second Reel. Make the practical change clear immediately."
        ),
    },
    {
        "day": "Wednesday",
        "hour_eat": 18,
        "format": "carousel",
        "pillar": "Digital Safety, Simply Explained",
        "brief": (
            "Choose a recent, verified privacy or digital-safety story. Explain the "
            "user impact and one safe, practical action; avoid alarmism and exploit detail."
        ),
    },
    {
        "day": "Thursday",
        "hour_eat": 19,
        "format": "reel",
        "pillar": "Devices & Gadgets in the News",
        "brief": (
            "Break down one recent device, chip, or consumer-tech announcement in a "
            "15-25 second Reel. Separate confirmed facts from claims."
        ),
    },
    {
        "day": "Friday",
        "hour_eat": 18,
        "format": "carousel",
        "pillar": "Big Tech, Plain English",
        "brief": (
            "Explain one notable recent technology-company or platform decision and "
            "what it could mean for ordinary users, creators, or businesses."
        ),
    },
    {
        "day": "Saturday",
        "hour_eat": 11,
        "format": "reel",
        "pillar": "One Tech Idea in 20 Seconds",
        "brief": (
            "Explain a technology concept behind a current trend in plain language. "
            "Use one concrete example and keep the Reel to 15-25 seconds."
        ),
    },
    {
        "day": "Sunday",
        "hour_eat": 17,
        "format": "carousel",
        "pillar": "The Tech Story of the Week",
        "brief": (
            "Pick the most useful verified AI/tech development from the past seven "
            "days. Tell the story simply and give readers one practical takeaway."
        ),
    },
]

SYSTEM_INSTRUCTION = """
You are a sharp, fact-conscious tech-news explainer. Write for everyday technology
users, creators, students, and small businesses, including readers in Kenya and
other emerging markets. Choose one timely, genuinely useful development rather
than a generic tutorial or listicle. Prefer a verified story published in the last
seven days; never invent a launch, date, statistic, feature, or claim. Distinguish
confirmed facts from speculation and say when a detail is unconfirmed.

Make the learning immediate: a surprising but accurate hook, plain-English
explanation, why it matters, and one practical takeaway. Each image must make
sense on its own because Facebook displays these as a bundle of photos. Keep
headlines punchy, body text short, and jargon explained in everyday language.
Avoid filler, repetitive engagement bait, income promises, and branding or logo
references. Never put clickable URLs in the caption; put source names, dates, and
links in the first comment. End Reels with a useful question or save CTA.
"""

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
FALLBACK_GEMINI_MODELS = ("gemini-3.6-flash", "gemini-3.5-flash-lite")
RETRYABLE_GEMINI_ERROR_CODES = {429, 500, 502, 503, 504}
GEMINI_MAX_ATTEMPTS = 3
GEMINI_RETRY_BASE_DELAY_SECONDS = 2


def get_daily_slot_eat(
    now: Optional[datetime] = None,
) -> tuple[dict, datetime]:
    """Return today's content slot and its scheduled publication time in EAT."""
    now = now or datetime.now(EAT_TZ)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    now = now.astimezone(EAT_TZ)
    slot = DAILY_SCHEDULE[now.weekday()]
    scheduled_at = now.replace(
        hour=slot["hour_eat"], minute=0, second=0, microsecond=0
    )
    return slot, scheduled_at


def _generate_content_with_fallback(client, model_name: str, contents: str, config):
    models = list(dict.fromkeys((model_name, *FALLBACK_GEMINI_MODELS)))
    for index, candidate in enumerate(models):
        for attempt in range(GEMINI_MAX_ATTEMPTS):
            try:
                response = client.models.generate_content(
                    model=candidate,
                    contents=contents,
                    config=config,
                )
            except genai.errors.APIError as exc:
                if exc.code == 404 and exc.status == "NOT_FOUND":
                    if index == len(models) - 1:
                        raise
                    print(
                        f"[!] Gemini model {candidate} is unavailable; "
                        f"trying {models[index + 1]}."
                    )
                    break
                if exc.code not in RETRYABLE_GEMINI_ERROR_CODES:
                    raise
                if attempt + 1 < GEMINI_MAX_ATTEMPTS:
                    delay = GEMINI_RETRY_BASE_DELAY_SECONDS * (2**attempt)
                    print(
                        f"[!] Gemini model {candidate} returned HTTP {exc.code}; "
                        f"retrying in {delay} seconds "
                        f"({attempt + 1}/{GEMINI_MAX_ATTEMPTS - 1})."
                    )
                    time.sleep(delay)
                    continue
                if index == len(models) - 1:
                    raise
                print(
                    f"[!] Gemini model {candidate} remains unavailable; "
                    f"trying {models[index + 1]}."
                )
                break
            else:
                if candidate != model_name:
                    print(f"[*] Gemini model fallback selected: {candidate}")
                return response, candidate


def _read_analytics_feedback(history_path: str | Path) -> str:
    history_path = Path(history_path)
    if not history_path.exists():
        return "No prior analytics. Prioritize timely, high-utility tech explainers."
    try:
        history = json.loads(history_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[!] Analytics history unavailable: {exc}")
        return "Analytics unavailable. Prioritize timely, high-utility tech explainers."
    if not isinstance(history, dict):
        print("[!] Analytics history is not a JSON object; ignoring it.")
        return "Analytics unavailable. Prioritize timely, high-utility tech explainers."
    winners = history.get("top_performing_topics", [])
    return f"Topics that performed well previously: {winners or 'not enough data'}."


def _normalize_carousel(post: CarouselPost, slot: dict) -> dict:
    slides = post.slides
    if not 5 <= len(slides) <= 6 or slides[0].slide_type != "cover":
        raise ValueError(f"{slot['day']} carousel must contain 5-6 slides and start with a cover")
    if slides[-1].slide_type != "summary_cta":
        raise ValueError(f"{slot['day']} carousel must end with a summary_cta slide")
    content = slides[1:-1]
    if not content:
        raise ValueError(f"{slot['day']} carousel must include content slides")

    return {
        "day": slot["day"],
        "title": slides[0].headline,
        "pillar": post.pillar or slot["pillar"],
        "tag": slot["pillar"],
        "cover_title": slides[0].headline,
        "cover_subtitle": " ".join(slides[0].body_points),
        "slides": [
            {
                "heading": slide.headline,
                "body": " • ".join(slide.body_points),
                "callout": slide.pro_tip_or_code or "",
                "tag": slide.badge_text,
                "slide_type": slide.slide_type,
            }
            for slide in content
        ],
        "closing_takeaway": " ".join(slides[-1].body_points),
        "discussion_question": (
            slides[-1].pro_tip_or_code
            or "Which step will you try first? Share your experience below."
        ),
        "caption": post.caption,
        "first_comment": post.first_comment,
    }


def _normalize_reel(post: ReelPost, slot: dict) -> dict:
    if not 3 <= post.total_duration_seconds <= 90:
        raise ValueError(f"{slot['day']} Reel duration must be between 3 and 90 seconds")
    if not post.scenes:
        raise ValueError(f"{slot['day']} Reel must contain at least one scene")
    script_parts = [scene.voiceover_text.strip() for scene in post.scenes if scene.voiceover_text.strip()]
    if not script_parts:
        raise ValueError(f"{slot['day']} Reel has no voiceover")
    return {
        "day": slot["day"],
        "title": post.hook_title,
        "hook": post.hook_title,
        "script": " ".join(script_parts),
        "scenes": [scene.model_dump() for scene in post.scenes],
        "visual_keywords": [scene.visual_prompt for scene in post.scenes],
        "caption": post.caption,
        "first_comment": post.first_comment,
    }


def generate_daily_post(
    past_topics: Optional[list[str]] = None,
    winning_topics: Optional[list[str]] = None,
    now: Optional[datetime] = None,
) -> dict:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY environment variable is missing.")

    slot, scheduled_at = get_daily_slot_eat(now)
    if scheduled_at <= (now or datetime.now(EAT_TZ)).astimezone(EAT_TZ):
        raise ValueError(
            f"Today's {slot['day']} publish time has passed; refusing to schedule "
            "a post in the past."
        )

    model_name = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    client = genai.Client(api_key=api_key)
    feedback = _read_analytics_feedback(DEFAULT_HISTORY_PATH)
    avoid_topics = past_topics or []
    winners = winning_topics or []

    schema = CarouselPost if slot["format"] == "carousel" else ReelPost
    request_text = f"""
Create today's {slot['day']} {slot['format']}.
Pillar: {slot['pillar']}
Brief: {slot['brief']}
Scheduled time (EAT): {scheduled_at.strftime('%Y-%m-%d %H:%M %Z')}
Previously used topics to avoid repeating: {avoid_topics[-60:]}
Topics that have performed well (use only as inspiration): {winners[:10]}
Analytics context: {feedback}

Research current reliable sources and select one relevant development published
within the last seven days. If no suitable recent development can be verified,
choose a current feature or trend and state clearly that it is not breaking news.
Use source names and publication dates in the first comment; include a link there
when available. Do not invent dates or statistics.

For a carousel, create a bundle of 5-6 distinct photo cards: a strong hook, a
simple explanation of what happened, why it matters, a practical takeaway, and
a concise closing question. Keep each card independently understandable. Use
one main idea per card, headlines of 3-8 words, and no more than 25 words of
body text per card. The cover should promise a specific useful learning, not a
generic guide. Put the key fact or practical action in the card callout.

For a Reel, write 3-4 scenes totaling 15-25 seconds. Open with the clearest
surprising fact, explain one implication, and finish with one useful action or
question. Keep on-screen text brief and voiceover natural.
"""
    config_kwargs = {
        "system_instruction": SYSTEM_INSTRUCTION,
        "response_mime_type": "application/json",
        "response_schema": schema,
    }
    config_kwargs["tools"] = [types.Tool(google_search=types.GoogleSearch())]
    print(f"Generating today's {slot['day']} ({slot['format'].upper()}) — {slot['pillar']}...")
    response, _ = _generate_content_with_fallback(
        client=client,
        model_name=model_name,
        contents=request_text,
        config=types.GenerateContentConfig(**config_kwargs),
    )
    parsed = response.parsed
    if parsed is None:
        if not response.text:
            raise RuntimeError(f"Gemini returned no structured content for {slot['day']}")
        parsed = schema.model_validate_json(response.text)
    else:
        parsed = schema.model_validate(parsed)

    normalized = (
        _normalize_carousel(parsed, slot)
        if slot["format"] == "carousel"
        else _normalize_reel(parsed, slot)
    )
    normalized["format"] = slot["format"]
    normalized["scheduled_unix_time"] = int(scheduled_at.timestamp())
    normalized["scheduled_readable_eat"] = scheduled_at.strftime("%Y-%m-%d %H:%M EAT")
    previous_titles = {title.strip().casefold() for title in avoid_topics}
    if normalized["title"].strip().casefold() in previous_titles:
        raise ValueError(
            f"Gemini repeated a recently used topic: {normalized['title']!r}; "
            "refusing to publish."
        )
    return normalized
