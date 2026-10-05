"""ORM models. Importing this package registers every table on ``Base.metadata``."""

from .assessment import Submission, SubmissionAnswer
from .assignments import Assignment, LabSession, LabVariant
from .content import Course, Lab, LabTask, Module, TwinModelRecord
from .identity import Group, GroupMember, User
from .materials import Document, DocumentChunk
from .runs import ControlEvent, Telemetry, TwinRun
from .tutor import TutorConversation, TutorMessage

__all__ = [
    "Assignment",
    "ControlEvent",
    "Course",
    "Document",
    "DocumentChunk",
    "Group",
    "GroupMember",
    "Lab",
    "LabSession",
    "LabTask",
    "LabVariant",
    "Module",
    "Submission",
    "SubmissionAnswer",
    "Telemetry",
    "TutorConversation",
    "TutorMessage",
    "TwinModelRecord",
    "TwinRun",
    "User",
]
