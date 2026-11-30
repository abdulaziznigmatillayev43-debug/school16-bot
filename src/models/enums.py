from enum import StrEnum


class Role(StrEnum):
    NONE = "none"
    STUDENT = "student"
    TEACHER = "teacher"
    PARENT = "parent"
    ADMIN = "admin"


class TicketStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class TicketKind(StrEnum):
    DIRECTOR = "director"
    ADMIN = "admin"
    SUGGESTION = "suggestion"
    COMPLAINT = "complaint"
