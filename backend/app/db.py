"""Lược đồ CSDL (SQLModel = SQLAlchemy + Pydantic).

models ──< runs >── videos
               │
               └── run_metrics (1–1, chỉ số ở ngưỡng mặc định)
comparisons: một nhóm run cùng video để so sánh
Mảng điểm theo snippet không nằm trong CSDL mà ở file JSON (runs.result_path).
"""
import json
import uuid
from datetime import datetime, timezone
from typing import Iterator, List, Optional

from sqlalchemy import event
from sqlmodel import Field, Session, SQLModel, create_engine

from . import config


def now() -> datetime:
    return datetime.now(timezone.utc)


def short_id() -> str:
    return uuid.uuid4().hex[:12]


class Model(SQLModel, table=True):
    __tablename__ = "models"
    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(index=True, unique=True)
    name: str
    kind: str = "vadclip"
    checkpoint_path: Optional[str] = None
    description: str = ""
    available: bool = True          # False khi file checkpoint không còn
    created_at: datetime = Field(default_factory=now)


class Video(SQLModel, table=True):
    __tablename__ = "videos"
    id: Optional[int] = Field(default=None, primary_key=True)
    sha256: str = Field(index=True)
    filename: str
    path: Optional[str] = None      # None khi file đã bị xoá do vượt dung lượng
    source: str = "upload"          # upload | sample
    sample_id: Optional[str] = Field(default=None, index=True)
    size_bytes: int = 0
    duration: float = 0.0
    fps: float = 30.0
    frames: int = 0
    width: int = 0
    height: int = 0
    label: Optional[str] = None     # lớp của video (với video mẫu UCF-Crime)
    gt_json: Optional[str] = None   # ground truth: [[start_s, end_s], ...]; None = không có GT
    created_at: datetime = Field(default_factory=now)
    last_used_at: datetime = Field(default_factory=now)

    @property
    def gt(self) -> Optional[List[List[float]]]:
        return json.loads(self.gt_json) if self.gt_json is not None else None


class Run(SQLModel, table=True):
    __tablename__ = "runs"
    id: str = Field(default_factory=short_id, primary_key=True)
    video_id: int = Field(foreign_key="videos.id", index=True)
    model_id: int = Field(foreign_key="models.id", index=True)
    status: str = Field(default="queued", index=True)   # queued | running | done | error
    config_key: str = ""            # frame_sampling/crop — cùng video + model + config thì dùng lại
    threshold: float = config.DEFAULT_THRESHOLD
    device: Optional[str] = None
    error: Optional[str] = None
    n_snippets: int = 0
    extract_s: Optional[float] = None
    model_s: Optional[float] = None
    total_s: Optional[float] = None
    result_path: Optional[str] = None
    created_at: datetime = Field(default_factory=now, index=True)
    finished_at: Optional[datetime] = None


class RunMetrics(SQLModel, table=True):
    __tablename__ = "run_metrics"
    run_id: str = Field(foreign_key="runs.id", primary_key=True)
    has_gt: bool = False
    threshold: float = config.DEFAULT_THRESHOLD
    auc_c: Optional[float] = None
    ap_c: Optional[float] = None
    auc_a: Optional[float] = None
    ap_a: Optional[float] = None
    iou: Optional[float] = None
    delay_s: Optional[float] = None
    false_alarm_rate: Optional[float] = None
    n_segments: int = 0
    n_false_alarm: int = 0
    n_missed: int = 0
    max_score: float = 0.0
    top_class: Optional[str] = None


class Comparison(SQLModel, table=True):
    __tablename__ = "comparisons"
    id: str = Field(default_factory=short_id, primary_key=True)
    video_id: int = Field(foreign_key="videos.id", index=True)
    name: str = ""
    run_ids_json: str = "[]"
    created_at: datetime = Field(default_factory=now)

    @property
    def run_ids(self) -> List[str]:
        return json.loads(self.run_ids_json)


engine = create_engine(config.DB_URL, connect_args={"check_same_thread": False}
                       if config.DB_URL.startswith("sqlite") else {})

if config.DB_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(conn, _):
        cur = conn.cursor()
        # journal "delete" an toàn hơn WAL khi file nằm trên volume mạng (Modal)
        cur.execute("PRAGMA journal_mode=DELETE")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()


def init_db() -> None:
    SQLModel.metadata.create_all(engine)


def session() -> Session:
    return Session(engine, expire_on_commit=False)


def get_session() -> Iterator[Session]:  # dependency cho FastAPI
    with session() as s:
        yield s
