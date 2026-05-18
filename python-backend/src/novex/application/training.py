from __future__ import annotations

import time
from typing import Any

from pivot.api.errors import ApiError
from pivot.domain.training import (
    AppReleaseSummary,
    AppSummary,
    CreateAppRequest,
    CreateTrainingTaskRequest,
    GenerateTrainingQuizRequest,
    GenerateTrainingQuizResponse,
    LearningProgress,
    ModelProfileRef,
    ModelUsage,
    PublishAppRequest,
    QuizAnswerResult,
    QuizAttemptSummary,
    QuizDetail,
    QuizSubmissionResult,
    RagAnswer,
    RagAskRequest,
    RagCitation,
    RagFeedbackHooks,
    RagFeedbackResponse,
    RagRetrievalSummary,
    SubmitQuizRequest,
    TenantLearningRecord,
    TrainingAskResponse,
    TrainingFeedbackRequest,
    TrainingFeedbackResponse,
    TrainingMaterial,
    TrainingRagFeedbackRequest,
    TrainingRagFeedbackResponse,
    TrainingTaskDetail,
    TrainingTaskSummary,
    TrainingWorkspace,
    TrainingWorkspaceStats,
    UpdateAppRequest,
)
from pivot.infrastructure.repositories.training import TrainingRepository

VALID_FEEDBACK_TYPES = {"useful", "not_useful", "citation_issue", "quiz_issue"}
VALID_QUESTION_TYPES = {"single_choice", "multiple_choice", "true_false"}


class TrainingApplicationService:
    def __init__(self, repository: TrainingRepository) -> None:
        self.repository = repository

    async def list_apps(self) -> list[AppSummary]:
        return await self.repository.list_apps()

    async def create_app(
        self,
        *,
        user_id: str,
        request: CreateAppRequest,
    ) -> AppSummary:
        return await self.repository.create_app(
            user_id=user_id,
            code=_required_text(request.code, "code"),
            name=_required_text(request.name, "name"),
            app_type=_normalize_app_type(request.app_type),
            brand_config=_json_object(request.brand_config, "brand_config"),
            default_config=_json_object(request.default_config, "default_config"),
            visibility=_normalize_visibility(request.visibility),
            default_dataset_id=request.default_dataset_id,
            visible_role_codes=request.visible_role_codes,
        )

    async def update_app(
        self,
        *,
        user_id: str,
        app_id: str,
        request: UpdateAppRequest,
    ) -> AppSummary:
        app = await self.repository.update_app(
            user_id=user_id,
            app_id=app_id,
            name=(_required_text(request.name, "name") if request.name is not None else None),
            app_type=(
                _normalize_app_type(request.app_type) if request.app_type is not None else None
            ),
            brand_config=(
                _json_object(request.brand_config, "brand_config")
                if request.brand_config is not None
                else None
            ),
            default_config=(
                _json_object(request.default_config, "default_config")
                if request.default_config is not None
                else None
            ),
            visibility=(
                _normalize_visibility(request.visibility)
                if request.visibility is not None
                else None
            ),
            status=(_normalize_app_status(request.status) if request.status is not None else None),
            default_dataset_id=request.default_dataset_id,
            visible_role_codes=request.visible_role_codes,
        )
        if app is None:
            raise _not_found("app")
        return app

    async def publish_app(
        self,
        *,
        user_id: str,
        app_id: str,
        request: PublishAppRequest,
    ) -> AppReleaseSummary:
        release = await self.repository.publish_app(
            user_id=user_id,
            app_id=app_id,
            version=(
                _required_text(request.version, "version") if request.version is not None else None
            ),
        )
        if release is None:
            raise _not_found("app")
        return release

    async def workspace(self, user_id: str) -> TrainingWorkspace:
        app = await self.repository.visible_training_app(user_id)
        if app is None:
            raise _not_found("training app")
        tasks = await self.list_tasks(user_id)
        records = await self.repository.self_learning_records(user_id)
        notifications = await self.repository.notifications(user_id)
        return TrainingWorkspace(
            app=app,
            tasks=tasks,
            records=records,
            notifications=notifications,
            stats=TrainingWorkspaceStats(
                pending_tasks=sum(1 for task in tasks if task.progress.status != "completed"),
                pending_quizzes=sum(
                    1
                    for task in tasks
                    if task.quiz_count > 0 and task.progress.status != "completed"
                ),
                completed_tasks=sum(1 for record in records if record.status == "completed"),
                qa_count=sum(record.qa_count for record in records),
            ),
        )

    async def list_tasks(self, user_id: str) -> list[TrainingTaskSummary]:
        return await self.repository.task_summaries(user_id=user_id, enforce_visible=True)

    async def list_admin_tasks(self, user_id: str) -> list[TrainingTaskSummary]:
        return await self.repository.task_summaries(user_id=user_id, enforce_visible=False)

    async def task_detail(self, user_id: str, task_id: str) -> TrainingTaskDetail:
        return await self._task_detail(
            user_id=user_id,
            task_id=task_id,
            enforce_visible=True,
        )

    async def admin_task_detail(self, user_id: str, task_id: str) -> TrainingTaskDetail:
        return await self._task_detail(
            user_id=user_id,
            task_id=task_id,
            enforce_visible=False,
        )

    async def create_task(
        self,
        *,
        user_id: str,
        request: CreateTrainingTaskRequest,
    ) -> TrainingTaskDetail:
        title = _required_text(request.title, "title")
        status = "published" if request.publish else "draft"
        if request.app_id is not None and not await self.repository.app_exists(request.app_id):
            raise _not_found("app")
        dataset_ids = list(request.dataset_ids)
        if not dataset_ids and request.app_id is not None:
            dataset_ids = await self.repository.default_app_dataset_ids(request.app_id)
        visible_role_codes = request.visible_role_codes or [
            "employee",
            "training_manager",
            "customer_admin",
        ]
        quiz_payload = None
        if request.quiz is not None:
            quiz_payload = {
                "title": _required_text(request.quiz.title, "quiz.title"),
                "description": request.quiz.description,
                "status": status,
                "passing_score": (
                    request.quiz.passing_score if request.quiz.passing_score is not None else 80.0
                ),
                "max_attempts": max(1, min(request.quiz.max_attempts or 3, 10)),
                "questions": [
                    {
                        "question_type": _normalize_question_type(question.question_type),
                        "prompt": _required_text(question.prompt, "question.prompt"),
                        "options": question.options,
                        "correct_answer": _normalize_required_answer(
                            question.correct_answer,
                            "question.correct_answer",
                        ),
                        "explanation": question.explanation,
                        "citation_refs": question.citation_refs,
                        "weak_point": question.weak_point,
                        "points": max(
                            question.points if question.points is not None else 1.0,
                            0.0,
                        ),
                    }
                    for question in request.quiz.questions
                ],
            }
        task_id = await self.repository.create_task(
            user_id=user_id,
            app_id=request.app_id,
            title=title,
            description=request.description,
            due_at=request.due_at,
            status=status,
            dataset_ids=dataset_ids,
            visible_role_codes=visible_role_codes,
            quiz=quiz_payload,
        )
        return await self.admin_task_detail(user_id, task_id)

    async def publish_task(
        self,
        *,
        user_id: str,
        task_id: str,
    ) -> TrainingTaskDetail:
        published = await self.repository.publish_task(task_id)
        if not published:
            raise _not_found("training task")
        return await self.admin_task_detail(user_id, task_id)

    async def start_task(self, user_id: str, task_id: str) -> LearningProgress:
        await self._visible_task(user_id, task_id)
        return await self._progress(
            user_id=user_id,
            task_id=task_id,
            progress_floor=10,
            qa_increment=0,
            citation_increment=0,
            quiz_increment=0,
            complete=False,
        )

    async def ask(
        self,
        *,
        user_id: str,
        task_id: str,
        request: RagAskRequest,
    ) -> TrainingAskResponse:
        task = await self._visible_task(user_id, task_id)
        question = request.question.strip()
        if not question:
            raise _invalid("question is required")
        dataset_ids = await self.repository.task_dataset_ids(task_id)
        if not dataset_ids:
            raise _invalid("training task has no bound dataset")
        materials = await self.repository.task_materials(task_id)
        citations = _citations(materials, request.top_k or 5)
        answer = _deterministic_answer(task, question, citations)
        run = await self.repository.insert_rag_run(
            user_id=user_id,
            task_id=task_id,
            dataset_ids=dataset_ids,
            question=question,
            answer=answer,
            citation_count=len(citations),
        )
        progress = await self._progress(
            user_id=user_id,
            task_id=task_id,
            progress_floor=50,
            qa_increment=1,
            citation_increment=0,
            quiz_increment=0,
            complete=False,
        )
        rag_run_id = str(run["rag_run_id"])
        return TrainingAskResponse(
            rag=RagAnswer(
                question=question,
                answer=answer,
                citations=citations,
                conversation_id=request.conversation_id or str(run["run_id"]),
                run_id=str(run["run_id"]),
                rag_run_id=rag_run_id,
                trace_id=str(run["trace_id"]),
                prompt_version="python-training-rag-v1",
                model_profile=ModelProfileRef(),
                usage=ModelUsage(
                    input_units=len(question),
                    output_units=len(answer),
                    estimated_cost="0",
                ),
                latency_ms=0,
                retrieval=RagRetrievalSummary(
                    top_k=request.top_k or 5,
                    rerank_enabled=bool(request.rerank),
                    vector_status="not_configured",
                    vector_error=None,
                    vector_hit_count=0,
                    keyword_hit_count=len(citations),
                    recorded_hit_count=len(citations),
                    returned_hit_count=len(citations),
                ),
                feedback=RagFeedbackHooks(
                    rag_run_id=rag_run_id,
                    useful_url=f"/api/admin/knowledge/rag-runs/{rag_run_id}/feedback",
                    citation_issue_url=(
                        f"/api/admin/knowledge/rag-runs/{rag_run_id}/feedback?type=citation_issue"
                    ),
                ),
            ),
            progress=progress,
        )

    async def citation_click(self, user_id: str, task_id: str) -> LearningProgress:
        await self._visible_task(user_id, task_id)
        return await self._progress(
            user_id=user_id,
            task_id=task_id,
            progress_floor=55,
            qa_increment=0,
            citation_increment=1,
            quiz_increment=0,
            complete=False,
        )

    async def quiz_detail(self, user_id: str, task_id: str) -> QuizDetail:
        await self._visible_task(user_id, task_id)
        detail = await self._quiz_detail_or_none(user_id, task_id, enforce_visible=True)
        if detail is None:
            raise _not_found("training quiz")
        return detail

    async def generate_quiz(
        self,
        *,
        user_id: str,
        task_id: str,
        request: GenerateTrainingQuizRequest,
        enforce_visible: bool = True,
    ) -> GenerateTrainingQuizResponse:
        if enforce_visible:
            await self._visible_task(user_id, task_id)
        else:
            await self._admin_task(user_id, task_id)
        existing = await self._quiz_detail_or_none(
            user_id,
            task_id,
            enforce_visible=enforce_visible,
        )
        if existing is not None:
            return GenerateTrainingQuizResponse(
                quiz_id=existing.quiz.id,
                question_count=existing.quiz.question_count,
                rag={"trace_id": f"trace-{existing.quiz.id}", "citation_count": 0},
            )
        topic = request.topic.strip()
        if not topic:
            raise _invalid("topic is required")
        question_type = request.question_types[0] if request.question_types else "single_choice"
        if question_type not in VALID_QUESTION_TYPES:
            raise _invalid(f"unsupported question type: {question_type}")
        materials = await self.repository.task_materials(task_id)
        quiz_id = await self.repository.create_generated_quiz(
            user_id=user_id,
            task_id=task_id,
            title=f"{topic} Quiz",
            question_type=question_type,
            prompt=f"Which option best matches the training topic: {topic}?",
            options=[
                {"id": "A", "text": topic},
                {"id": "B", "text": "Unrelated"},
            ],
            correct_answer=["A"],
            citation_refs=[_citation_ref(material) for material in materials[:1]],
        )
        return GenerateTrainingQuizResponse(
            quiz_id=quiz_id,
            question_count=1,
            rag={"trace_id": f"trace-{quiz_id}", "citation_count": min(len(materials), 1)},
        )

    async def create_quiz_attempt(
        self,
        *,
        user_id: str,
        task_id: str,
    ) -> QuizAttemptSummary:
        await self._visible_task(user_id, task_id)
        detail = await self.quiz_detail(user_id, task_id)
        if detail.latest_attempt is not None and detail.latest_attempt.status == "in_progress":
            return detail.latest_attempt
        attempt_count = await self.repository.count_quiz_attempts(
            user_id=user_id,
            quiz_id=detail.quiz.id,
        )
        if attempt_count >= detail.quiz.max_attempts:
            raise _invalid("max quiz attempts reached")
        max_score = sum(question.points for question in detail.questions)
        attempt = await self.repository.insert_quiz_attempt(
            user_id=user_id,
            task_id=task_id,
            quiz_id=detail.quiz.id,
            max_score=max_score,
        )
        await self.start_task(user_id, task_id)
        return attempt

    async def submit_quiz_attempt(
        self,
        *,
        user_id: str,
        attempt_id: str,
        request: SubmitQuizRequest,
    ) -> QuizSubmissionResult:
        attempt = await self.repository.attempt_for_submit(
            user_id=user_id,
            attempt_id=attempt_id,
        )
        if attempt is None:
            raise _not_found("quiz attempt")
        if str(attempt["status"]) != "in_progress":
            raise _invalid("quiz attempt has already been submitted")
        quiz_id = str(attempt["quiz_id"])
        task_id = str(attempt["task_id"])
        submitted = {
            answer.question_id: _normalize_answer(answer.answer) for answer in request.answers
        }
        questions = await self.repository.private_quiz_questions(quiz_id)
        if not questions:
            raise _invalid("quiz has no questions")

        answer_results: list[QuizAnswerResult] = []
        awarded = 0.0
        max_score = 0.0
        for question in questions:
            answer = submitted.get(question.id, [])
            correct_answer = _normalize_answer(question.correct_answer)
            correct = answer == correct_answer
            points_awarded = question.points if correct else 0.0
            awarded += points_awarded
            max_score += question.points
            await self.repository.insert_quiz_answer(
                attempt_id=attempt_id,
                question_id=question.id,
                answer=answer,
                correct=correct,
                points_awarded=points_awarded,
                feedback=question.explanation,
            )
            if not correct and question.weak_point:
                await self.repository.upsert_weak_point(
                    task_id=task_id,
                    quiz_id=quiz_id,
                    user_id=user_id,
                    weak_point=question.weak_point,
                    attempt_id=attempt_id,
                )
            answer_results.append(
                QuizAnswerResult(
                    question_id=question.id,
                    prompt=question.prompt,
                    question_type=question.question_type,
                    answer=answer,
                    correct_answer=correct_answer,
                    correct=correct,
                    points_awarded=points_awarded,
                    points=question.points,
                    explanation=question.explanation,
                    citation_refs=question.citation_refs,
                    weak_point=question.weak_point,
                )
            )
        score = (awarded / max_score) * 100.0 if max_score else 0.0
        passed = score >= float(attempt["passing_score"])
        await self.repository.finish_quiz_attempt(
            attempt_id=attempt_id,
            score=score,
            max_score=max_score,
            passed=passed,
        )
        progress = await self._progress(
            user_id=user_id,
            task_id=task_id,
            progress_floor=100 if passed else 80,
            qa_increment=0,
            citation_increment=0,
            quiz_increment=1,
            complete=passed,
        )
        finished = await self.repository.attempt_by_id(attempt_id)
        if finished is None:
            raise _not_found("quiz attempt")
        return QuizSubmissionResult(
            attempt=finished,
            answers=answer_results,
            weak_points=await self.repository.weak_points_for_task(
                user_id=user_id,
                task_id=task_id,
            ),
            progress=progress,
        )

    async def records(self, user_id: str) -> list[Any]:
        return await self.repository.self_learning_records(user_id)

    async def tenant_records(self) -> list[TenantLearningRecord]:
        return await self.repository.tenant_learning_records()

    async def notifications(self, user_id: str) -> list[Any]:
        return await self.repository.notifications(user_id)

    async def record_feedback(
        self,
        *,
        user_id: str,
        task_id: str,
        request: TrainingFeedbackRequest,
    ) -> TrainingFeedbackResponse:
        await self._visible_task(user_id, task_id)
        feedback_type = _normalize_feedback_type(request.feedback_type)
        return await self.repository.record_feedback(
            user_id=user_id,
            task_id=task_id,
            feedback_type=feedback_type,
            rag_run_id=request.rag_run_id,
            quiz_attempt_id=request.quiz_attempt_id,
            useful=request.useful,
            citation_labels=request.citation_labels or [],
            comment=request.comment,
            metadata=request.metadata or {},
        )

    async def record_rag_feedback(
        self,
        *,
        user_id: str,
        task_id: str,
        rag_run_id: str,
        request: TrainingRagFeedbackRequest,
    ) -> TrainingRagFeedbackResponse:
        await self._visible_task(user_id, task_id)
        feedback_type = _normalize_feedback_type(
            request.feedback_type or ("not_useful" if request.useful is False else "useful")
        )
        feedback_payload = {
            "feedback_type": feedback_type,
            "useful": request.useful,
            "citation_labels": request.citation_labels,
            "comment": request.comment,
            "metadata": request.metadata or {},
            "recorded_at": str(int(time.time())),
        }
        rag = await self.repository.record_rag_feedback(
            user_id=user_id,
            rag_run_id=rag_run_id,
            feedback=feedback_payload,
        )
        if rag is None:
            raise _not_found("rag run")
        training_feedback = await self.repository.record_feedback(
            user_id=user_id,
            task_id=task_id,
            feedback_type=feedback_type,
            rag_run_id=rag_run_id,
            quiz_attempt_id=None,
            useful=request.useful,
            citation_labels=request.citation_labels,
            comment=request.comment,
            metadata=request.metadata or {},
        )
        return TrainingRagFeedbackResponse(
            rag_feedback=RagFeedbackResponse(
                rag_run_id=str(rag["rag_run_id"]),
                run_id=str(rag["run_id"]),
                trace_id=str(rag["trace_id"]),
                feedback=dict(rag["feedback"]),
            ),
            training_feedback=training_feedback,
        )

    async def _visible_task(self, user_id: str, task_id: str) -> TrainingTaskSummary:
        tasks = await self.repository.task_summaries(
            user_id=user_id,
            task_id=task_id,
            enforce_visible=True,
        )
        if not tasks:
            raise _not_found("training task")
        return tasks[0]

    async def _admin_task(self, user_id: str, task_id: str) -> TrainingTaskSummary:
        tasks = await self.repository.task_summaries(
            user_id=user_id,
            task_id=task_id,
            enforce_visible=False,
        )
        if not tasks:
            raise _not_found("training task")
        return tasks[0]

    async def _task_detail(
        self,
        *,
        user_id: str,
        task_id: str,
        enforce_visible: bool,
    ) -> TrainingTaskDetail:
        task = (
            await self._visible_task(user_id, task_id)
            if enforce_visible
            else await self._admin_task(user_id, task_id)
        )
        materials = await self.repository.task_materials(task_id)
        quiz = await self._quiz_detail_or_none(
            user_id,
            task_id,
            enforce_visible=enforce_visible,
        )
        notification = await self.repository.notification_for_task(
            user_id=user_id,
            task_id=task_id,
        )
        return TrainingTaskDetail(
            task=task,
            materials=materials,
            quiz=quiz,
            notification=notification,
        )

    async def _quiz_detail_or_none(
        self,
        user_id: str,
        task_id: str,
        enforce_visible: bool,
    ) -> QuizDetail | None:
        quiz = await self.repository.quiz_summary(
            task_id=task_id,
            enforce_visible=enforce_visible,
        )
        if quiz is None:
            return None
        return QuizDetail(
            quiz=quiz,
            questions=await self.repository.public_quiz_questions(quiz.id),
            latest_attempt=await self.repository.latest_attempt(
                user_id=user_id,
                quiz_id=quiz.id,
            ),
        )

    async def _progress(
        self,
        *,
        user_id: str,
        task_id: str,
        progress_floor: int,
        qa_increment: int,
        citation_increment: int,
        quiz_increment: int,
        complete: bool,
    ) -> LearningProgress:
        return await self.repository.upsert_progress(
            user_id=user_id,
            task_id=task_id,
            progress_floor=progress_floor,
            qa_increment=qa_increment,
            citation_increment=citation_increment,
            quiz_increment=quiz_increment,
            complete=complete,
        )


def _citations(materials: list[TrainingMaterial], top_k: int) -> list[RagCitation]:
    citations: list[RagCitation] = []
    for index, material in enumerate(materials[:top_k], start=1):
        citations.append(
            RagCitation(
                index=index,
                label=f"[{index}]",
                chunk_id=f"training-material-{material.id}",
                dataset_id=material.dataset_id,
                document_id=material.id,
                document_title=material.title or material.dataset_name,
                page_no=None,
                section_path=None,
                snippet=f"Training material from {material.dataset_name}",
                rank=index,
                sources=[material.dataset_name],
                vector_score=None,
                keyword_score=1.0,
                hybrid_score=1.0,
                rerank_score=None,
            )
        )
    return citations


def _deterministic_answer(
    task: TrainingTaskSummary,
    question: str,
    citations: list[RagCitation],
) -> str:
    citation_text = " ".join(citation.label for citation in citations)
    suffix = f" {citation_text}" if citation_text else ""
    return f"{task.title}: {question}{suffix}"


def _citation_ref(material: TrainingMaterial) -> dict[str, Any]:
    return {"label": material.title or material.dataset_name, "dataset_id": material.dataset_id}


def _required_text(value: str, field: str) -> str:
    trimmed = value.strip()
    if not trimmed:
        raise _invalid(f"{field} is required")
    return trimmed


def _json_object(value: dict[str, Any] | None, field: str) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    raise _invalid(f"{field} must be a JSON object")


def _normalize_app_type(value: str) -> str:
    normalized = value.strip()
    if normalized in {"chat", "knowledge", "training", "agent_workspace"}:
        return normalized
    raise _invalid(f"unsupported app type: {normalized}")


def _normalize_app_status(value: str | None) -> str:
    normalized = (value or "active").strip()
    if normalized in {"active", "draft", "archived", "deleted"}:
        return normalized
    raise _invalid(f"unsupported app status: {normalized}")


def _normalize_visibility(value: str | None) -> str:
    normalized = (value or "private").strip()
    if normalized in {"private", "tenant", "public"}:
        return normalized
    raise _invalid(f"unsupported visibility: {normalized}")


def _normalize_question_type(value: str) -> str:
    normalized = value.strip()
    if normalized in VALID_QUESTION_TYPES:
        return normalized
    raise _invalid(f"unsupported question type: {normalized}")


def _normalize_feedback_type(value: str) -> str:
    normalized = value.strip()
    if normalized not in VALID_FEEDBACK_TYPES:
        raise _invalid(f"unsupported feedback type: {normalized}")
    return normalized


def _normalize_required_answer(values: list[str], field: str) -> list[str]:
    normalized = _normalize_answer(values)
    if not normalized:
        raise _invalid(f"{field} is required")
    return normalized


def _normalize_answer(values: list[str]) -> list[str]:
    normalized = sorted({value.strip() for value in values if value.strip()})
    return list(normalized)


def _not_found(resource: str) -> ApiError:
    return ApiError.not_found("training_not_found", f"{resource} was not found")


def _invalid(message: str) -> ApiError:
    return ApiError.bad_request("invalid_training_request", message)
