from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class AppSummary(BaseModel):
    id: str
    code: str
    name: str
    app_type: str
    status: str
    brand_config: dict[str, Any]
    default_config: dict[str, Any]
    visibility: str
    entry_url: Optional[str]
    default_dataset_id: Optional[str]
    published_version: Optional[str]
    draft_version: Optional[str]
    created_at: str
    updated_at: str


class AppReleaseSummary(BaseModel):
    id: str
    app_id: str
    version: str
    status: str
    config_snapshot: dict[str, Any]
    published_at: Optional[str]
    created_at: str


class CreateAppRequest(BaseModel):
    code: str
    name: str
    app_type: str
    brand_config: Optional[dict[str, Any]] = None
    default_config: Optional[dict[str, Any]] = None
    visibility: Optional[str] = None
    default_dataset_id: Optional[str] = None
    visible_role_codes: list[str] = Field(default_factory=list)


class UpdateAppRequest(BaseModel):
    name: Optional[str] = None
    app_type: Optional[str] = None
    brand_config: Optional[dict[str, Any]] = None
    default_config: Optional[dict[str, Any]] = None
    visibility: Optional[str] = None
    status: Optional[str] = None
    default_dataset_id: Optional[str] = None
    visible_role_codes: Optional[list[str]] = None


class PublishAppRequest(BaseModel):
    version: Optional[str] = None


class LearningProgress(BaseModel):
    status: str
    progress_percent: int
    qa_count: int
    citation_click_count: int
    quiz_attempt_count: int
    started_at: Optional[str]
    completed_at: Optional[str]
    last_activity_at: Optional[str]


class TrainingTaskSummary(BaseModel):
    id: str
    app_id: Optional[str]
    title: str
    description: Optional[str]
    status: str
    due_at: Optional[str]
    visibility: str
    material_count: int
    quiz_count: int
    progress: LearningProgress
    created_at: str
    updated_at: str


class TrainingMaterial(BaseModel):
    id: str
    dataset_id: str
    dataset_name: str
    title: Optional[str]
    sort_order: int


class QuizSummary(BaseModel):
    id: str
    task_id: str
    title: str
    description: Optional[str]
    status: str
    passing_score: float
    max_attempts: int
    question_count: int
    published_at: Optional[str]


class QuizQuestion(BaseModel):
    id: str
    question_type: str
    prompt: str
    options: list[dict[str, Any]]
    citation_refs: list[dict[str, Any]]
    sort_order: int
    points: float


class QuizQuestionPrivate(QuizQuestion):
    correct_answer: list[str]
    explanation: Optional[str]
    weak_point: Optional[str]


class QuizAttemptSummary(BaseModel):
    id: str
    task_id: str
    quiz_id: str
    user_id: str
    status: str
    score: float
    max_score: float
    passed: bool
    started_at: str
    submitted_at: Optional[str]


class QuizDetail(BaseModel):
    quiz: QuizSummary
    questions: list[QuizQuestion]
    latest_attempt: Optional[QuizAttemptSummary]


class NotificationStatus(BaseModel):
    id: str
    task_id: str
    task_title: str
    channel: str
    status: str
    scheduled_at: Optional[str]
    sent_at: Optional[str]
    read_at: Optional[str]
    metadata: dict[str, Any]


class TrainingTaskDetail(BaseModel):
    task: TrainingTaskSummary
    materials: list[TrainingMaterial]
    quiz: Optional[QuizDetail]
    notification: Optional[NotificationStatus]


class LearningRecord(BaseModel):
    task_id: str
    task_title: str
    due_at: Optional[str]
    status: str
    progress_percent: int
    qa_count: int
    citation_click_count: int
    quiz_attempt_count: int
    best_score: Optional[float]
    passed: bool
    weak_points: list[str]
    started_at: Optional[str]
    completed_at: Optional[str]
    last_activity_at: Optional[str]


class TenantLearningRecord(BaseModel):
    user_id: str
    display_name: str
    assigned_count: int
    completed_count: int
    average_progress: int
    qa_count: int
    quiz_attempt_count: int
    passed_quiz_count: int
    weak_points: list[str]


class WeakPointSummary(BaseModel):
    weak_point: str
    wrong_count: int


class TrainingWorkspaceStats(BaseModel):
    pending_tasks: int
    pending_quizzes: int
    completed_tasks: int
    qa_count: int


class TrainingWorkspace(BaseModel):
    app: AppSummary
    tasks: list[TrainingTaskSummary]
    records: list[LearningRecord]
    notifications: list[NotificationStatus]
    stats: TrainingWorkspaceStats


class RagAskRequest(BaseModel):
    question: str
    conversation_id: Optional[str] = None
    top_k: Optional[int] = None
    rerank: Optional[bool] = None
    streaming: Optional[bool] = None


class RagCitation(BaseModel):
    index: int
    label: str
    chunk_id: str
    dataset_id: str
    document_id: str
    document_title: str
    page_no: Optional[int]
    section_path: Optional[str]
    snippet: str
    rank: int
    sources: list[str]
    vector_score: Optional[float]
    keyword_score: Optional[float]
    hybrid_score: float
    rerank_score: Optional[float]


class RagRetrievalSummary(BaseModel):
    top_k: int
    rerank_enabled: bool
    vector_status: str
    vector_error: Optional[str]
    vector_hit_count: int
    keyword_hit_count: int
    recorded_hit_count: int
    returned_hit_count: int


class RagFeedbackHooks(BaseModel):
    rag_run_id: str
    useful_url: str
    citation_issue_url: str


class ModelUsage(BaseModel):
    input_units: int = 0
    output_units: int = 0
    estimated_cost: str = "0"


class ModelProfileRef(BaseModel):
    provider_type: str = "mock"
    deployment_id: str = "python-deterministic"
    model_profile_id: str = "python-deterministic"
    model_name: str = "python-deterministic-rag"


class RagAnswer(BaseModel):
    question: str
    answer: str
    citations: list[RagCitation]
    conversation_id: str
    run_id: str
    rag_run_id: str
    trace_id: str
    prompt_version: str
    model_profile: ModelProfileRef
    usage: ModelUsage
    latency_ms: int
    retrieval: RagRetrievalSummary
    feedback: RagFeedbackHooks


class TrainingAskResponse(BaseModel):
    rag: RagAnswer
    progress: LearningProgress


class TrainingFeedbackRequest(BaseModel):
    feedback_type: str
    rag_run_id: Optional[str] = None
    quiz_attempt_id: Optional[str] = None
    useful: Optional[bool] = None
    citation_labels: Optional[list[str]] = None
    comment: Optional[str] = None
    metadata: Optional[dict[str, Any]] = None


class TrainingRagFeedbackRequest(BaseModel):
    feedback_type: Optional[str] = None
    useful: Optional[bool] = None
    citation_labels: list[str] = Field(default_factory=list)
    comment: Optional[str] = None
    metadata: Optional[dict[str, Any]] = None


class TrainingFeedbackResponse(BaseModel):
    id: str
    task_id: Optional[str]
    feedback_type: str
    created_at: str


class RagFeedbackResponse(BaseModel):
    rag_run_id: str
    run_id: str
    trace_id: str
    feedback: dict[str, Any]


class TrainingRagFeedbackResponse(BaseModel):
    rag_feedback: RagFeedbackResponse
    training_feedback: TrainingFeedbackResponse


class GenerateTrainingQuizRequest(BaseModel):
    topic: str
    difficulty: Optional[str] = None
    count: Optional[int] = None
    question_types: list[str] = Field(default_factory=list)


class GenerateTrainingQuizResponse(BaseModel):
    quiz_id: str
    question_count: int
    rag: dict[str, Any]


class CreateQuizQuestionRequest(BaseModel):
    question_type: str
    prompt: str
    options: list[dict[str, Any]] = Field(default_factory=list)
    correct_answer: list[str] = Field(default_factory=list)
    explanation: Optional[str] = None
    citation_refs: list[dict[str, Any]] = Field(default_factory=list)
    weak_point: Optional[str] = None
    points: Optional[float] = None


class CreateQuizRequest(BaseModel):
    title: str
    description: Optional[str] = None
    passing_score: Optional[float] = None
    max_attempts: Optional[int] = None
    questions: list[CreateQuizQuestionRequest] = Field(default_factory=list)


class CreateTrainingTaskRequest(BaseModel):
    app_id: Optional[str] = None
    title: str
    description: Optional[str] = None
    due_at: Optional[str] = None
    dataset_ids: list[str] = Field(default_factory=list)
    visible_role_codes: list[str] = Field(default_factory=list)
    quiz: Optional[CreateQuizRequest] = None
    publish: Optional[bool] = None


class QuizAnswerSubmission(BaseModel):
    question_id: str
    answer: list[str] = Field(default_factory=list)


class SubmitQuizRequest(BaseModel):
    answers: list[QuizAnswerSubmission] = Field(default_factory=list)


class QuizAnswerResult(BaseModel):
    question_id: str
    prompt: str
    question_type: str
    answer: list[str]
    correct_answer: list[str]
    correct: bool
    points_awarded: float
    points: float
    explanation: Optional[str]
    citation_refs: list[dict[str, Any]]
    weak_point: Optional[str]


class QuizSubmissionResult(BaseModel):
    attempt: QuizAttemptSummary
    answers: list[QuizAnswerResult]
    weak_points: list[WeakPointSummary]
    progress: LearningProgress
