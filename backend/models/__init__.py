"""模型注册：导入全部模型类，保证 Base.metadata 完整（供 create_all）。"""

from models.agent import AgentActionExecution, AgentEvent, AgentRun
from models.blindspot import BlindspotProfile
from models.conversation import Conversation, ConversationAttachment, Message
from models.learning_event import LearningEvent, LearningEvidence
from models.intervention import InterventionProposal
from models.identity import AuthSession, Membership, User, Workspace
from models.assessment import AssessmentAttempt, AssessmentSession, QuestionPresentation
from models.runtime import CapabilityInvocation, CapabilityJob, CapabilityJobEvent
from models.outbox import OutboxMessage
from models.learning_state import LearningStateSnapshot
from models.interview import InterviewSession, InterviewTurn
from models.fsrs import FsrsCard, RevisionQueue
from models.incentive import FocusSession
from models.material import Material
from models.policy import CoachPolicy
from models.profile import Profile
from models.provider import PROVIDER_PRESETS, LLMProvider
from models.quiz import QuizAttempt, QuizQuestion
from models.skill import MasteryScore, SkillGraphEdge, SkillTopic
from models.target import LearningPlan, LearningTarget, PlanStage, LearningTask
from models.task_action import TaskAction
from models.transfer import TransferAttempt
from models.usage_record import UsageRecord

__all__ = [
    "AgentEvent",
    "AgentRun",
    "AgentActionExecution",
    "BlindspotProfile",
    "Conversation",
    "ConversationAttachment",
    "Message",
    "LearningEvent",
    "LearningEvidence",
    "InterventionProposal",
    "FsrsCard",
    "RevisionQueue",
    "FocusSession",
    "Material",
    "CoachPolicy",
    "Profile",
    "LLMProvider",
    "PROVIDER_PRESETS",
    "QuizAttempt",
    "QuizQuestion",
    "MasteryScore",
    "SkillGraphEdge",
    "SkillTopic",
    "LearningPlan",
    "LearningTarget",
    "PlanStage",
    "LearningTask",
    "TransferAttempt",
    "UsageRecord",
]
