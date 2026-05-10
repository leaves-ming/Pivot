from __future__ import annotations

import json
from typing import Any, Mapping, cast

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from pivot.domain.training import (
    AppReleaseSummary,
    AppSummary,
    LearningProgress,
    LearningRecord,
    NotificationStatus,
    QuizAttemptSummary,
    QuizQuestion,
    QuizQuestionPrivate,
    QuizSummary,
    TenantLearningRecord,
    TrainingFeedbackResponse,
    TrainingMaterial,
    TrainingTaskSummary,
    WeakPointSummary,
)
from pivot.infrastructure.repositories.base import Repository, json_object


class TrainingRepository(Repository):
    def __init__(self, session: AsyncSession, tenant_id: str) -> None:
        super().__init__(session, tenant_id)

    async def list_apps(self) -> list[AppSummary]:
        result = await self.session.execute(
            text(
                f"""
                {APP_SUMMARY_SELECT_SQL}
                ORDER BY app.updated_at DESC
                """
            ),
            self.tenant_bindings,
        )
        rows = result.mappings().all()
        guard = self.require_tenant_guard()
        for row in rows:
            guard.assert_row(row)
        return [_app_from_row(row) for row in rows]

    async def app_by_id(self, app_id: str) -> AppSummary | None:
        result = await self.session.execute(
            text(
                f"""
                {APP_SUMMARY_SELECT_SQL}
                  AND app.id = CAST(:app_id AS uuid)
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "app_id": app_id},
        )
        row = result.mappings().first()
        if row is None:
            return None
        self.require_tenant_guard().assert_row(row)
        return _app_from_row(row)

    async def create_app(
        self,
        *,
        user_id: str,
        code: str,
        name: str,
        app_type: str,
        brand_config: dict[str, Any],
        default_config: dict[str, Any],
        visibility: str,
        default_dataset_id: str | None,
        visible_role_codes: list[str],
    ) -> AppSummary:
        result = await self.session.execute(
            text(
                """
                INSERT INTO ai_app (
                    tenant_id,
                    code,
                    name,
                    app_type,
                    brand_config,
                    default_config,
                    owner_id,
                    visibility,
                    status,
                    created_by
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    :code,
                    :name,
                    :app_type,
                    CAST(:brand_config AS jsonb),
                    CAST(:default_config AS jsonb),
                    CAST(:user_id AS uuid),
                    :visibility,
                    'active',
                    CAST(:user_id AS uuid)
                )
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "code": code,
                "name": name,
                "app_type": app_type,
                "brand_config": json.dumps(brand_config),
                "default_config": json.dumps(default_config),
                "visibility": visibility,
            },
        )
        app_id_value = result.scalar_one_or_none()
        if app_id_value is None:
            raise ValueError("created app insert did not return id")
        app_id = str(app_id_value)
        if default_dataset_id is not None:
            await self.bind_app_dataset(
                app_id=app_id,
                dataset_id=default_dataset_id,
                user_id=user_id,
            )
        await self.upsert_app_visible_roles(
            app_id=app_id,
            user_id=user_id,
            role_codes=visible_role_codes,
            replace=False,
        )
        await self.insert_app_release(
            app_id=app_id,
            version="0.1.0-draft",
            status="draft",
            user_id=user_id,
        )
        app = await self.app_by_id(app_id)
        if app is None:
            raise ValueError("created app was not found")
        return app

    async def update_app(
        self,
        *,
        user_id: str,
        app_id: str,
        name: str | None,
        app_type: str | None,
        brand_config: dict[str, Any] | None,
        default_config: dict[str, Any] | None,
        visibility: str | None,
        status: str | None,
        default_dataset_id: str | None,
        visible_role_codes: list[str] | None,
    ) -> AppSummary | None:
        result = await self.session.execute(
            text(
                """
                UPDATE ai_app
                SET name = COALESCE(:name, name),
                    app_type = COALESCE(:app_type, app_type),
                    brand_config = COALESCE(CAST(:brand_config AS jsonb), brand_config),
                    default_config = COALESCE(CAST(:default_config AS jsonb), default_config),
                    visibility = COALESCE(:visibility, visibility),
                    status = COALESCE(:status, status),
                    updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:app_id AS uuid)
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "app_id": app_id,
                "name": name,
                "app_type": app_type,
                "brand_config": (json.dumps(brand_config) if brand_config is not None else None),
                "default_config": (
                    json.dumps(default_config) if default_config is not None else None
                ),
                "visibility": visibility,
                "status": status,
            },
        )
        if result.scalar_one_or_none() is None:
            return None
        if default_dataset_id is not None:
            await self.bind_app_dataset(
                app_id=app_id,
                dataset_id=default_dataset_id,
                user_id=user_id,
            )
            await self.session.execute(
                text(
                    """
                    UPDATE ai_app
                    SET default_config = jsonb_set(
                            default_config,
                            '{default_dataset_id}',
                            to_jsonb(CAST(:default_dataset_id AS text)),
                            true
                        ),
                        updated_at = now()
                    WHERE tenant_id = CAST(:tenant_id AS uuid)
                      AND id = CAST(:app_id AS uuid)
                    """
                ),
                {
                    **self.tenant_bindings,
                    "app_id": app_id,
                    "default_dataset_id": default_dataset_id,
                },
            )
        if visible_role_codes is not None:
            await self.upsert_app_visible_roles(
                app_id=app_id,
                user_id=user_id,
                role_codes=visible_role_codes,
                replace=True,
            )
        return await self.app_by_id(app_id)

    async def publish_app(
        self,
        *,
        user_id: str,
        app_id: str,
        version: str | None,
    ) -> AppReleaseSummary | None:
        result = await self.session.execute(
            text(
                """
                WITH snapshot AS (
                    SELECT jsonb_build_object(
                        'app_type', app.app_type,
                        'brand_config', app.brand_config,
                        'default_config', app.default_config,
                        'visibility', app.visibility
                    ) AS config_snapshot
                    FROM ai_app app
                    WHERE app.tenant_id = CAST(:tenant_id AS uuid)
                      AND app.id = CAST(:app_id AS uuid)
                ),
                inserted AS (
                    INSERT INTO ai_app_release (
                        app_id,
                        version,
                        status,
                        config_snapshot,
                        published_at,
                        created_by
                    )
                    SELECT
                        CAST(:app_id AS uuid),
                        COALESCE(:version, 'release-' || to_char(now(), 'YYYYMMDDHH24MISS')),
                        'published',
                        snapshot.config_snapshot,
                        now(),
                        CAST(:user_id AS uuid)
                    FROM snapshot
                    ON CONFLICT (app_id, version)
                    DO UPDATE SET
                        status = 'published',
                        config_snapshot = EXCLUDED.config_snapshot,
                        published_at = now()
                    RETURNING
                        id::text AS id,
                        app_id::text AS app_id,
                        version,
                        status,
                        config_snapshot,
                        published_at::text AS published_at,
                        created_at::text AS created_at
                ),
                updated AS (
                    UPDATE ai_app
                    SET status = 'active',
                        updated_at = now()
                    WHERE tenant_id = CAST(:tenant_id AS uuid)
                      AND id = CAST(:app_id AS uuid)
                    RETURNING id
                )
                SELECT inserted.*
                FROM inserted, updated
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "app_id": app_id,
                "version": version,
            },
        )
        row = result.mappings().first()
        return _release_from_row(row) if row is not None else None

    async def app_exists(self, app_id: str) -> bool:
        result = await self.session.execute(
            text(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM ai_app
                    WHERE tenant_id = CAST(:tenant_id AS uuid)
                      AND id = CAST(:app_id AS uuid)
                      AND status <> 'deleted'
                )
                """
            ),
            {**self.tenant_bindings, "app_id": app_id},
        )
        return bool(result.scalar_one_or_none())

    async def default_app_dataset_ids(self, app_id: str) -> list[str]:
        result = await self.session.execute(
            text(
                """
                SELECT binding.dataset_id::text
                FROM ai_app_dataset_binding binding
                WHERE binding.tenant_id = CAST(:tenant_id AS uuid)
                  AND binding.app_id = CAST(:app_id AS uuid)
                ORDER BY binding.sort_order ASC
                """
            ),
            {**self.tenant_bindings, "app_id": app_id},
        )
        return [str(row[0]) for row in result.all()]

    async def bind_app_dataset(
        self,
        *,
        app_id: str,
        dataset_id: str,
        user_id: str,
    ) -> None:
        await self.session.execute(
            text(
                """
                INSERT INTO ai_app_dataset_binding (
                    tenant_id,
                    app_id,
                    dataset_id,
                    binding_type,
                    required,
                    sort_order,
                    created_by
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:app_id AS uuid),
                    CAST(:dataset_id AS uuid),
                    'default',
                    true,
                    0,
                    CAST(:user_id AS uuid)
                )
                ON CONFLICT (app_id, dataset_id, binding_type) DO NOTHING
                """
            ),
            {
                **self.tenant_bindings,
                "app_id": app_id,
                "dataset_id": dataset_id,
                "user_id": user_id,
            },
        )

    async def upsert_app_visible_roles(
        self,
        *,
        app_id: str,
        user_id: str,
        role_codes: list[str],
        replace: bool,
    ) -> None:
        if replace:
            await self.session.execute(
                text(
                    """
                    DELETE FROM ai_app_visible_role
                    WHERE tenant_id = CAST(:tenant_id AS uuid)
                      AND app_id = CAST(:app_id AS uuid)
                    """
                ),
                {**self.tenant_bindings, "app_id": app_id},
            )
        for role_code in role_codes:
            await self.session.execute(
                text(
                    """
                    INSERT INTO ai_app_visible_role (tenant_id, app_id, role_id, created_by)
                    SELECT
                        CAST(:tenant_id AS uuid),
                        CAST(:app_id AS uuid),
                        role.id,
                        CAST(:user_id AS uuid)
                    FROM sys_tenant_role role
                    WHERE role.tenant_id = CAST(:tenant_id AS uuid)
                      AND role.code = :role_code
                    ON CONFLICT (app_id, role_id) DO NOTHING
                    """
                ),
                {
                    **self.tenant_bindings,
                    "app_id": app_id,
                    "user_id": user_id,
                    "role_code": role_code,
                },
            )

    async def insert_app_release(
        self,
        *,
        app_id: str,
        version: str,
        status: str,
        user_id: str,
    ) -> None:
        await self.session.execute(
            text(
                """
                INSERT INTO ai_app_release (
                    app_id,
                    version,
                    status,
                    config_snapshot,
                    published_at,
                    created_by
                )
                SELECT
                    app.id,
                    :version,
                    :status,
                    jsonb_build_object(
                        'app_type', app.app_type,
                        'brand_config', app.brand_config,
                        'default_config', app.default_config,
                        'visibility', app.visibility
                    ),
                    CASE WHEN :status = 'published' THEN now() ELSE NULL END,
                    CAST(:user_id AS uuid)
                FROM ai_app app
                WHERE app.id = CAST(:app_id AS uuid)
                ON CONFLICT (app_id, version) DO NOTHING
                """
            ),
            {
                "app_id": app_id,
                "version": version,
                "status": status,
                "user_id": user_id,
            },
        )

    async def create_task(
        self,
        *,
        user_id: str,
        app_id: str | None,
        title: str,
        description: str | None,
        due_at: str | None,
        status: str,
        dataset_ids: list[str],
        visible_role_codes: list[str],
        quiz: dict[str, Any] | None,
    ) -> str:
        result = await self.session.execute(
            text(
                """
                INSERT INTO training_task (
                    tenant_id,
                    app_id,
                    title,
                    description,
                    status,
                    due_at,
                    owner_id,
                    visibility,
                    created_by,
                    published_at,
                    metadata
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:app_id AS uuid),
                    :title,
                    :description,
                    :status,
                    CAST(:due_at AS timestamptz),
                    CAST(:user_id AS uuid),
                    'private',
                    CAST(:user_id AS uuid),
                    CASE WHEN :status = 'published' THEN now() ELSE NULL END,
                    '{}'::jsonb
                )
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "app_id": app_id,
                "title": title,
                "description": description,
                "status": status,
                "due_at": due_at,
            },
        )
        task_id_value = result.scalar_one_or_none()
        if task_id_value is None:
            raise ValueError("created training task insert did not return id")
        task_id = str(task_id_value)
        await self.bind_task_datasets(task_id=task_id, dataset_ids=dataset_ids)
        await self.upsert_task_visible_roles(
            task_id=task_id,
            user_id=user_id,
            role_codes=visible_role_codes,
            replace=False,
        )
        if quiz is not None:
            await self.insert_quiz(
                user_id=user_id,
                task_id=task_id,
                quiz=quiz,
                publish=status == "published",
            )
        return task_id

    async def publish_task(self, task_id: str) -> bool:
        result = await self.session.execute(
            text(
                """
                UPDATE training_task
                SET status = 'published',
                    published_at = COALESCE(published_at, now()),
                    updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:task_id AS uuid)
                RETURNING id::text
                """
            ),
            {**self.tenant_bindings, "task_id": task_id},
        )
        return result.scalar_one_or_none() is not None

    async def bind_task_datasets(
        self,
        *,
        task_id: str,
        dataset_ids: list[str],
    ) -> None:
        for index, dataset_id in enumerate(dataset_ids):
            await self.session.execute(
                text(
                    """
                    INSERT INTO training_task_material (
                        tenant_id,
                        task_id,
                        dataset_id,
                        title,
                        sort_order
                    )
                    SELECT
                        CAST(:tenant_id AS uuid),
                        CAST(:task_id AS uuid),
                        dataset.id,
                        dataset.name,
                        :sort_order
                    FROM ai_dataset dataset
                    WHERE dataset.tenant_id = CAST(:tenant_id AS uuid)
                      AND dataset.id = CAST(:dataset_id AS uuid)
                    ON CONFLICT (task_id, dataset_id) DO NOTHING
                    """
                ),
                {
                    **self.tenant_bindings,
                    "task_id": task_id,
                    "dataset_id": dataset_id,
                    "sort_order": index,
                },
            )

    async def upsert_task_visible_roles(
        self,
        *,
        task_id: str,
        user_id: str,
        role_codes: list[str],
        replace: bool,
    ) -> None:
        if replace:
            await self.session.execute(
                text(
                    """
                    DELETE FROM training_task_visible_role
                    WHERE tenant_id = CAST(:tenant_id AS uuid)
                      AND task_id = CAST(:task_id AS uuid)
                    """
                ),
                {**self.tenant_bindings, "task_id": task_id},
            )
        for role_code in role_codes:
            await self.session.execute(
                text(
                    """
                    INSERT INTO training_task_visible_role (tenant_id, task_id, role_id, created_by)
                    SELECT
                        CAST(:tenant_id AS uuid),
                        CAST(:task_id AS uuid),
                        role.id,
                        CAST(:user_id AS uuid)
                    FROM sys_tenant_role role
                    WHERE role.tenant_id = CAST(:tenant_id AS uuid)
                      AND role.code = :role_code
                    ON CONFLICT (task_id, role_id) DO NOTHING
                    """
                ),
                {
                    **self.tenant_bindings,
                    "task_id": task_id,
                    "user_id": user_id,
                    "role_code": role_code,
                },
            )

    async def insert_quiz(
        self,
        *,
        user_id: str,
        task_id: str,
        quiz: dict[str, Any],
        publish: bool,
    ) -> None:
        result = await self.session.execute(
            text(
                """
                INSERT INTO training_quiz (
                    tenant_id,
                    task_id,
                    title,
                    description,
                    status,
                    passing_score,
                    max_attempts,
                    created_by,
                    published_at
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:task_id AS uuid),
                    :title,
                    :description,
                    CASE WHEN :publish THEN 'published' ELSE 'draft' END,
                    :passing_score,
                    :max_attempts,
                    CAST(:user_id AS uuid),
                    CASE WHEN :publish THEN now() ELSE NULL END
                )
                RETURNING id::text
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "task_id": task_id,
                "title": quiz["title"],
                "description": quiz["description"],
                "publish": publish,
                "passing_score": quiz["passing_score"],
                "max_attempts": quiz["max_attempts"],
            },
        )
        quiz_id_value = result.scalar_one_or_none()
        if quiz_id_value is None:
            raise ValueError("created quiz insert did not return id")
        quiz_id = str(quiz_id_value)
        for index, question in enumerate(cast(list[dict[str, Any]], quiz["questions"]), start=1):
            await self.session.execute(
                text(
                    """
                    INSERT INTO training_quiz_question (
                        tenant_id,
                        quiz_id,
                        question_type,
                        prompt,
                        options,
                        correct_answer,
                        explanation,
                        citation_refs,
                        weak_point,
                        sort_order,
                        points
                    )
                    VALUES (
                        CAST(:tenant_id AS uuid),
                        CAST(:quiz_id AS uuid),
                        :question_type,
                        :prompt,
                        CAST(:options AS jsonb),
                        CAST(:correct_answer AS jsonb),
                        :explanation,
                        CAST(:citation_refs AS jsonb),
                        :weak_point,
                        :sort_order,
                        :points
                    )
                    """
                ),
                {
                    **self.tenant_bindings,
                    "quiz_id": quiz_id,
                    "question_type": question["question_type"],
                    "prompt": question["prompt"],
                    "options": json.dumps(question["options"]),
                    "correct_answer": json.dumps(question["correct_answer"]),
                    "explanation": question["explanation"],
                    "citation_refs": json.dumps(question["citation_refs"]),
                    "weak_point": question["weak_point"],
                    "sort_order": index,
                    "points": question["points"],
                },
            )

    async def visible_training_app(self, user_id: str) -> AppSummary | None:
        result = await self.session.execute(
            text(VISIBLE_TRAINING_APP_SQL),
            {**self.tenant_bindings, "user_id": user_id},
        )
        row = result.mappings().first()
        if row is not None:
            self.require_tenant_guard().assert_row(row)
        return _app_from_row(row) if row is not None else None

    async def task_summaries(
        self,
        *,
        user_id: str,
        task_id: str | None = None,
        enforce_visible: bool = True,
    ) -> list[TrainingTaskSummary]:
        result = await self.session.execute(
            text(TRAINING_TASK_SUMMARY_SQL),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "task_id": task_id,
                "enforce_visible": enforce_visible,
            },
        )
        return [_task_from_row(row) for row in result.mappings().all()]

    async def task_materials(self, task_id: str) -> list[TrainingMaterial]:
        result = await self.session.execute(
            text(
                """
                SELECT
                    material.id::text AS id,
                    material.dataset_id::text AS dataset_id,
                    dataset.name AS dataset_name,
                    material.title,
                    material.sort_order
                FROM training_task_material material
                JOIN ai_dataset dataset ON dataset.id = material.dataset_id
                WHERE material.tenant_id = CAST(:tenant_id AS uuid)
                  AND material.task_id = CAST(:task_id AS uuid)
                ORDER BY material.sort_order ASC
                """
            ),
            {**self.tenant_bindings, "task_id": task_id},
        )
        return [TrainingMaterial.model_validate(dict(row)) for row in result.mappings().all()]

    async def quiz_summary(
        self,
        *,
        task_id: str,
        enforce_visible: bool,
    ) -> QuizSummary | None:
        result = await self.session.execute(
            text(
                """
                SELECT
                    quiz.id::text AS id,
                    quiz.task_id::text AS task_id,
                    quiz.title,
                    quiz.description,
                    quiz.status,
                    quiz.passing_score,
                    quiz.max_attempts,
                    count(question.id)::bigint AS question_count,
                    quiz.published_at::text AS published_at
                FROM training_quiz quiz
                LEFT JOIN training_quiz_question question ON question.quiz_id = quiz.id
                WHERE quiz.tenant_id = CAST(:tenant_id AS uuid)
                  AND quiz.task_id = CAST(:task_id AS uuid)
                  AND (:enforce_visible = false OR quiz.status = 'published')
                GROUP BY quiz.id
                ORDER BY quiz.published_at DESC NULLS LAST, quiz.created_at DESC
                LIMIT 1
                """
            ),
            {
                **self.tenant_bindings,
                "task_id": task_id,
                "enforce_visible": enforce_visible,
            },
        )
        row = result.mappings().first()
        return _quiz_summary_from_row(row) if row is not None else None

    async def public_quiz_questions(self, quiz_id: str) -> list[QuizQuestion]:
        questions = await self.private_quiz_questions(quiz_id)
        return [
            QuizQuestion(
                id=question.id,
                question_type=question.question_type,
                prompt=question.prompt,
                options=question.options,
                citation_refs=question.citation_refs,
                sort_order=question.sort_order,
                points=question.points,
            )
            for question in questions
        ]

    async def private_quiz_questions(self, quiz_id: str) -> list[QuizQuestionPrivate]:
        result = await self.session.execute(
            text(
                """
                SELECT
                    id::text AS id,
                    question_type,
                    prompt,
                    options,
                    correct_answer,
                    explanation,
                    citation_refs,
                    weak_point,
                    sort_order,
                    points
                FROM training_quiz_question
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND quiz_id = CAST(:quiz_id AS uuid)
                ORDER BY sort_order ASC
                """
            ),
            {**self.tenant_bindings, "quiz_id": quiz_id},
        )
        return [_private_question_from_row(row) for row in result.mappings().all()]

    async def latest_attempt(
        self,
        *,
        user_id: str,
        quiz_id: str,
    ) -> QuizAttemptSummary | None:
        result = await self.session.execute(
            text(
                QUIZ_ATTEMPT_SQL
                + """
                  AND quiz_id = CAST(:quiz_id AS uuid)
                ORDER BY created_at DESC
                LIMIT 1
                """
            ),
            {**self.tenant_bindings, "user_id": user_id, "quiz_id": quiz_id},
        )
        row = result.mappings().first()
        return _attempt_from_row(row) if row is not None else None

    async def attempt_by_id(self, attempt_id: str) -> QuizAttemptSummary | None:
        result = await self.session.execute(
            text(QUIZ_ATTEMPT_BY_ID_SQL),
            {**self.tenant_bindings, "attempt_id": attempt_id},
        )
        row = result.mappings().first()
        return _attempt_from_row(row) if row is not None else None

    async def attempt_for_submit(
        self,
        *,
        user_id: str,
        attempt_id: str,
    ) -> Mapping[str, Any] | None:
        result = await self.session.execute(
            text(
                """
                SELECT
                    attempt.id::text AS id,
                    attempt.task_id::text AS task_id,
                    attempt.quiz_id::text AS quiz_id,
                    attempt.user_id::text AS user_id,
                    attempt.status,
                    quiz.passing_score
                FROM training_quiz_attempt attempt
                JOIN training_quiz quiz ON quiz.id = attempt.quiz_id
                WHERE attempt.tenant_id = CAST(:tenant_id AS uuid)
                  AND attempt.id = CAST(:attempt_id AS uuid)
                  AND attempt.user_id = CAST(:user_id AS uuid)
                """
            ),
            {**self.tenant_bindings, "user_id": user_id, "attempt_id": attempt_id},
        )
        row = result.mappings().first()
        return cast(Mapping[str, Any], row) if row is not None else None

    async def notification_for_task(
        self,
        *,
        user_id: str,
        task_id: str,
    ) -> NotificationStatus | None:
        result = await self.session.execute(
            text(NOTIFICATION_SQL + " AND notification.task_id = CAST(:task_id AS uuid) LIMIT 1"),
            {**self.tenant_bindings, "user_id": user_id, "task_id": task_id},
        )
        row = result.mappings().first()
        return _notification_from_row(row) if row is not None else None

    async def notifications(self, user_id: str) -> list[NotificationStatus]:
        result = await self.session.execute(
            text(NOTIFICATION_SQL + " ORDER BY notification.updated_at DESC LIMIT 50"),
            {**self.tenant_bindings, "user_id": user_id},
        )
        return [_notification_from_row(row) for row in result.mappings().all()]

    async def self_learning_records(self, user_id: str) -> list[LearningRecord]:
        result = await self.session.execute(
            text(LEARNING_RECORD_SQL),
            {**self.tenant_bindings, "user_id": user_id},
        )
        return [_learning_record_from_row(row) for row in result.mappings().all()]

    async def tenant_learning_records(self) -> list[TenantLearningRecord]:
        result = await self.session.execute(
            text(TENANT_LEARNING_RECORD_SQL),
            self.tenant_bindings,
        )
        return [_tenant_learning_record_from_row(row) for row in result.mappings().all()]

    async def task_dataset_ids(self, task_id: str) -> list[str]:
        result = await self.session.execute(
            text(
                """
                SELECT material.dataset_id::text
                FROM training_task_material material
                WHERE material.tenant_id = CAST(:tenant_id AS uuid)
                  AND material.task_id = CAST(:task_id AS uuid)
                ORDER BY material.sort_order ASC
                """
            ),
            {**self.tenant_bindings, "task_id": task_id},
        )
        return [str(row[0]) for row in result.all()]

    async def upsert_progress(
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
        result = await self.session.execute(
            text(
                """
                INSERT INTO training_learning_progress (
                    tenant_id,
                    task_id,
                    user_id,
                    status,
                    progress_percent,
                    qa_count,
                    citation_click_count,
                    quiz_attempt_count,
                    started_at,
                    completed_at,
                    last_activity_at
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:task_id AS uuid),
                    CAST(:user_id AS uuid),
                    CASE WHEN :complete THEN 'completed' ELSE 'in_progress' END,
                    :progress_floor,
                    :qa_increment,
                    :citation_increment,
                    :quiz_increment,
                    now(),
                    CASE WHEN :complete THEN now() ELSE NULL END,
                    now()
                )
                ON CONFLICT (task_id, user_id)
                DO UPDATE SET
                    status = CASE
                        WHEN :complete THEN 'completed'
                        WHEN training_learning_progress.status = 'completed' THEN 'completed'
                        ELSE 'in_progress'
                    END,
                    progress_percent = GREATEST(
                        training_learning_progress.progress_percent,
                        :progress_floor
                    ),
                    qa_count = training_learning_progress.qa_count + :qa_increment,
                    citation_click_count =
                        training_learning_progress.citation_click_count + :citation_increment,
                    quiz_attempt_count =
                        training_learning_progress.quiz_attempt_count + :quiz_increment,
                    started_at = COALESCE(training_learning_progress.started_at, now()),
                    completed_at = CASE
                        WHEN :complete THEN COALESCE(
                            training_learning_progress.completed_at,
                            now()
                        )
                        ELSE training_learning_progress.completed_at
                    END,
                    last_activity_at = now(),
                    updated_at = now()
                RETURNING
                    status,
                    progress_percent,
                    qa_count,
                    citation_click_count,
                    quiz_attempt_count,
                    started_at::text AS started_at,
                    completed_at::text AS completed_at,
                    last_activity_at::text AS last_activity_at
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "task_id": task_id,
                "progress_floor": progress_floor,
                "qa_increment": qa_increment,
                "citation_increment": citation_increment,
                "quiz_increment": quiz_increment,
                "complete": complete,
            },
        )
        row = result.mappings().one()
        progress: LearningProgress = LearningProgress.model_validate(dict(row))
        return progress

    async def insert_rag_run(
        self,
        *,
        user_id: str,
        task_id: str,
        dataset_ids: list[str],
        question: str,
        answer: str,
        citation_count: int,
    ) -> Mapping[str, Any]:
        result = await self.session.execute(
            text(
                """
                WITH run AS (
                    INSERT INTO ai_run (
                        tenant_id,
                        run_type,
                        status,
                        source_type,
                        source_id,
                        created_by,
                        budget_policy,
                        trace_id,
                        started_at,
                        finished_at
                    )
                    VALUES (
                        CAST(:tenant_id AS uuid),
                        'rag',
                        'succeeded',
                        'training_ask',
                        CAST(:task_id AS uuid),
                        CAST(:user_id AS uuid),
                        '{}'::jsonb,
                        'trace-' || gen_random_uuid()::text,
                        now(),
                        now()
                    )
                    RETURNING id, id::text AS run_id, trace_id
                ),
                rag AS (
                    INSERT INTO ai_rag_run (
                        run_id,
                        tenant_id,
                        dataset_ids,
                        question,
                        answer,
                        citation_count,
                        feedback
                    )
                    SELECT
                        run.id,
                        CAST(:tenant_id AS uuid),
                        ARRAY(
                            SELECT CAST(value AS uuid)
                            FROM jsonb_array_elements_text(CAST(:dataset_ids AS jsonb)) AS value
                        ),
                        :question,
                        :answer,
                        :citation_count,
                        jsonb_build_object('status', 'pending')
                    FROM run
                    RETURNING id::text AS rag_run_id
                )
                SELECT run.run_id, run.trace_id, rag.rag_run_id
                FROM run, rag
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "task_id": task_id,
                "dataset_ids": json.dumps(dataset_ids),
                "question": question,
                "answer": answer,
                "citation_count": citation_count,
            },
        )
        row = result.mappings().one()
        return cast(Mapping[str, Any], row)

    async def record_rag_feedback(
        self,
        *,
        user_id: str,
        rag_run_id: str,
        feedback: dict[str, Any],
    ) -> Mapping[str, Any] | None:
        result = await self.session.execute(
            text(
                """
                UPDATE ai_rag_run rag_run
                SET feedback = jsonb_set(
                        COALESCE(rag_run.feedback, '{}'::jsonb),
                        '{history}',
                        COALESCE(rag_run.feedback->'history', '[]'::jsonb)
                            || jsonb_build_array(CAST(:feedback AS jsonb)),
                        true
                    )
                    || jsonb_build_object('latest', CAST(:feedback AS jsonb))
                FROM ai_run run
                WHERE rag_run.run_id = run.id
                  AND rag_run.tenant_id = CAST(:tenant_id AS uuid)
                  AND rag_run.id = CAST(:rag_run_id AS uuid)
                  AND run.created_by = CAST(:user_id AS uuid)
                RETURNING
                    rag_run.id::text AS rag_run_id,
                    rag_run.run_id::text AS run_id,
                    run.trace_id,
                    rag_run.feedback
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "rag_run_id": rag_run_id,
                "feedback": json.dumps(feedback),
            },
        )
        row = result.mappings().first()
        return cast(Mapping[str, Any], row) if row is not None else None

    async def record_feedback(
        self,
        *,
        user_id: str,
        task_id: str | None,
        feedback_type: str,
        rag_run_id: str | None,
        quiz_attempt_id: str | None,
        useful: bool | None,
        citation_labels: list[str],
        comment: str | None,
        metadata: dict[str, Any],
    ) -> TrainingFeedbackResponse:
        result = await self.session.execute(
            text(
                """
                INSERT INTO training_feedback (
                    tenant_id,
                    task_id,
                    user_id,
                    feedback_type,
                    rag_run_id,
                    quiz_attempt_id,
                    payload,
                    comment
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:task_id AS uuid),
                    CAST(:user_id AS uuid),
                    :feedback_type,
                    CAST(:rag_run_id AS uuid),
                    CAST(:quiz_attempt_id AS uuid),
                    CAST(:payload AS jsonb),
                    :comment
                )
                RETURNING
                    id::text AS id,
                    task_id::text AS task_id,
                    feedback_type,
                    created_at::text AS created_at
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "task_id": task_id,
                "feedback_type": feedback_type,
                "rag_run_id": rag_run_id,
                "quiz_attempt_id": quiz_attempt_id,
                "payload": json.dumps(
                    {
                        "useful": useful,
                        "citation_labels": citation_labels,
                        "metadata": metadata,
                    }
                ),
                "comment": comment,
            },
        )
        row = result.mappings().one()
        feedback: TrainingFeedbackResponse = TrainingFeedbackResponse.model_validate(dict(row))
        return feedback

    async def count_quiz_attempts(self, *, user_id: str, quiz_id: str) -> int:
        result = await self.session.execute(
            text(
                """
                SELECT count(*)::bigint
                FROM training_quiz_attempt
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND quiz_id = CAST(:quiz_id AS uuid)
                  AND user_id = CAST(:user_id AS uuid)
                """
            ),
            {**self.tenant_bindings, "user_id": user_id, "quiz_id": quiz_id},
        )
        return int(result.scalar_one_or_none() or 0)

    async def insert_quiz_attempt(
        self,
        *,
        user_id: str,
        task_id: str,
        quiz_id: str,
        max_score: float,
    ) -> QuizAttemptSummary:
        result = await self.session.execute(
            text(
                """
                INSERT INTO training_quiz_attempt (
                    tenant_id,
                    task_id,
                    quiz_id,
                    user_id,
                    status,
                    score,
                    max_score
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:task_id AS uuid),
                    CAST(:quiz_id AS uuid),
                    CAST(:user_id AS uuid),
                    'in_progress',
                    0,
                    :max_score
                )
                RETURNING
                    id::text AS id,
                    task_id::text AS task_id,
                    quiz_id::text AS quiz_id,
                    user_id::text AS user_id,
                    status,
                    score,
                    max_score,
                    passed,
                    started_at::text AS started_at,
                    submitted_at::text AS submitted_at
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "task_id": task_id,
                "quiz_id": quiz_id,
                "max_score": max_score,
            },
        )
        row = result.mappings().one()
        return _attempt_from_row(row)

    async def insert_quiz_answer(
        self,
        *,
        attempt_id: str,
        question_id: str,
        answer: list[str],
        correct: bool,
        points_awarded: float,
        feedback: str | None,
    ) -> None:
        await self.session.execute(
            text(
                """
                INSERT INTO training_quiz_answer (
                    tenant_id,
                    attempt_id,
                    question_id,
                    answer,
                    correct,
                    points_awarded,
                    feedback
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:attempt_id AS uuid),
                    CAST(:question_id AS uuid),
                    CAST(:answer AS jsonb),
                    :correct,
                    :points_awarded,
                    :feedback
                )
                ON CONFLICT (attempt_id, question_id)
                DO UPDATE SET
                    answer = EXCLUDED.answer,
                    correct = EXCLUDED.correct,
                    points_awarded = EXCLUDED.points_awarded,
                    feedback = EXCLUDED.feedback
                """
            ),
            {
                **self.tenant_bindings,
                "attempt_id": attempt_id,
                "question_id": question_id,
                "answer": json.dumps(answer),
                "correct": correct,
                "points_awarded": points_awarded,
                "feedback": feedback,
            },
        )

    async def upsert_weak_point(
        self,
        *,
        task_id: str,
        quiz_id: str,
        user_id: str,
        weak_point: str,
        attempt_id: str,
    ) -> None:
        await self.session.execute(
            text(
                """
                INSERT INTO training_weak_point (
                    tenant_id,
                    task_id,
                    quiz_id,
                    user_id,
                    weak_point,
                    wrong_count,
                    last_attempt_id
                )
                VALUES (
                    CAST(:tenant_id AS uuid),
                    CAST(:task_id AS uuid),
                    CAST(:quiz_id AS uuid),
                    CAST(:user_id AS uuid),
                    :weak_point,
                    1,
                    CAST(:attempt_id AS uuid)
                )
                ON CONFLICT (task_id, user_id, weak_point)
                DO UPDATE SET
                    wrong_count = training_weak_point.wrong_count + 1,
                    last_attempt_id = EXCLUDED.last_attempt_id,
                    updated_at = now()
                """
            ),
            {
                **self.tenant_bindings,
                "task_id": task_id,
                "quiz_id": quiz_id,
                "user_id": user_id,
                "weak_point": weak_point,
                "attempt_id": attempt_id,
            },
        )

    async def finish_quiz_attempt(
        self,
        *,
        attempt_id: str,
        score: float,
        max_score: float,
        passed: bool,
    ) -> None:
        await self.session.execute(
            text(
                """
                UPDATE training_quiz_attempt
                SET status = 'submitted',
                    score = :score,
                    max_score = :max_score,
                    passed = :passed,
                    submitted_at = now(),
                    updated_at = now()
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND id = CAST(:attempt_id AS uuid)
                """
            ),
            {
                **self.tenant_bindings,
                "attempt_id": attempt_id,
                "score": score,
                "max_score": max_score,
                "passed": passed,
            },
        )

    async def weak_points_for_task(
        self,
        *,
        user_id: str,
        task_id: str,
    ) -> list[WeakPointSummary]:
        result = await self.session.execute(
            text(
                """
                SELECT weak_point, wrong_count
                FROM training_weak_point
                WHERE tenant_id = CAST(:tenant_id AS uuid)
                  AND task_id = CAST(:task_id AS uuid)
                  AND user_id = CAST(:user_id AS uuid)
                ORDER BY wrong_count DESC, updated_at DESC
                """
            ),
            {**self.tenant_bindings, "user_id": user_id, "task_id": task_id},
        )
        return [WeakPointSummary.model_validate(dict(row)) for row in result.mappings().all()]

    async def create_generated_quiz(
        self,
        *,
        user_id: str,
        task_id: str,
        title: str,
        question_type: str,
        prompt: str,
        options: list[dict[str, Any]],
        correct_answer: list[str],
        citation_refs: list[dict[str, Any]],
    ) -> str:
        result = await self.session.execute(
            text(
                """
                WITH quiz AS (
                    INSERT INTO training_quiz (
                        tenant_id,
                        task_id,
                        title,
                        description,
                        status,
                        passing_score,
                        max_attempts,
                        created_by,
                        published_at
                    )
                    VALUES (
                        CAST(:tenant_id AS uuid),
                        CAST(:task_id AS uuid),
                        :title,
                        'Generated by Python deterministic training runtime',
                        'published',
                        80,
                        3,
                        CAST(:user_id AS uuid),
                        now()
                    )
                    RETURNING id
                ),
                question AS (
                    INSERT INTO training_quiz_question (
                        tenant_id,
                        quiz_id,
                        question_type,
                        prompt,
                        options,
                        correct_answer,
                        explanation,
                        citation_refs,
                        weak_point,
                        sort_order,
                        points
                    )
                    SELECT
                        CAST(:tenant_id AS uuid),
                        quiz.id,
                        :question_type,
                        :prompt,
                        CAST(:options AS jsonb),
                        CAST(:correct_answer AS jsonb),
                        'Review the linked training material.',
                        CAST(:citation_refs AS jsonb),
                        'training_material_review',
                        0,
                        1
                    FROM quiz
                    RETURNING id
                )
                SELECT quiz.id::text
                FROM quiz
                """
            ),
            {
                **self.tenant_bindings,
                "user_id": user_id,
                "task_id": task_id,
                "title": title,
                "question_type": question_type,
                "prompt": prompt,
                "options": json.dumps(options),
                "correct_answer": json.dumps(correct_answer),
                "citation_refs": json.dumps(citation_refs),
            },
        )
        value = result.scalar_one_or_none()
        if value is None:
            raise ValueError("generated quiz insert did not return id")
        return str(value)


APP_SUMMARY_SELECT_SQL = """
SELECT
    app.id::text AS id,
    app.tenant_id::text AS tenant_id,
    app.code,
    app.name,
    app.app_type,
    app.status,
    app.brand_config,
    app.default_config,
    app.visibility,
    COALESCE(app.default_config->>'entry_url', app.default_config->>'entry') AS entry_url,
    COALESCE(
        app.default_config->>'default_dataset_id',
        (
            SELECT binding.dataset_id::text
            FROM ai_app_dataset_binding binding
            WHERE binding.app_id = app.id
              AND binding.binding_type = 'default'
            ORDER BY binding.sort_order ASC
            LIMIT 1
        )
    ) AS default_dataset_id,
    (
        SELECT release.version
        FROM ai_app_release release
        WHERE release.app_id = app.id
          AND release.status = 'published'
        ORDER BY release.published_at DESC NULLS LAST, release.created_at DESC
        LIMIT 1
    ) AS published_version,
    (
        SELECT release.version
        FROM ai_app_release release
        WHERE release.app_id = app.id
          AND release.status = 'draft'
        ORDER BY release.created_at DESC
        LIMIT 1
    ) AS draft_version,
    app.created_at::text AS created_at,
    app.updated_at::text AS updated_at
FROM ai_app app
WHERE app.tenant_id = CAST(:tenant_id AS uuid)
  AND app.status <> 'deleted'
"""


VISIBLE_TRAINING_APP_SQL = """
WITH user_roles AS (
    SELECT tenant_role.id
    FROM sys_tenant_user tenant_user
    JOIN sys_tenant_user_role tenant_user_role
        ON tenant_user_role.tenant_user_id = tenant_user.id
    JOIN sys_tenant_role tenant_role
        ON tenant_role.id = tenant_user_role.role_id
    WHERE tenant_user.tenant_id = CAST(:tenant_id AS uuid)
      AND tenant_user.user_id = CAST(:user_id AS uuid)
      AND tenant_user.status = 'active'
)
SELECT
    app.id::text AS id,
    app.tenant_id::text AS tenant_id,
    app.code,
    app.name,
    app.app_type,
    app.status,
    app.brand_config,
    app.default_config,
    app.visibility,
    COALESCE(app.default_config->>'entry_url', app.default_config->>'entry') AS entry_url,
    COALESCE(
        app.default_config->>'default_dataset_id',
        (
            SELECT binding.dataset_id::text
            FROM ai_app_dataset_binding binding
            WHERE binding.app_id = app.id
              AND binding.binding_type = 'default'
            ORDER BY binding.sort_order ASC
            LIMIT 1
        )
    ) AS default_dataset_id,
    (
        SELECT release.version
        FROM ai_app_release release
        WHERE release.app_id = app.id
          AND release.status = 'published'
        ORDER BY release.published_at DESC NULLS LAST, release.created_at DESC
        LIMIT 1
    ) AS published_version,
    (
        SELECT release.version
        FROM ai_app_release release
        WHERE release.app_id = app.id
          AND release.status = 'draft'
        ORDER BY release.created_at DESC
        LIMIT 1
    ) AS draft_version,
    app.created_at::text AS created_at,
    app.updated_at::text AS updated_at
FROM ai_app app
WHERE app.tenant_id = CAST(:tenant_id AS uuid)
  AND app.app_type = 'training'
  AND app.status <> 'deleted'
  AND (
    app.visibility = 'tenant'
    OR EXISTS (
        SELECT 1
        FROM ai_app_visible_role visible_role
        WHERE visible_role.app_id = app.id
          AND visible_role.role_id IN (SELECT id FROM user_roles)
    )
  )
ORDER BY app.updated_at DESC
LIMIT 1
"""

TRAINING_TASK_SUMMARY_SQL = """
WITH user_roles AS (
    SELECT tenant_role.id
    FROM sys_tenant_user tenant_user
    JOIN sys_tenant_user_role tenant_user_role
        ON tenant_user_role.tenant_user_id = tenant_user.id
    JOIN sys_tenant_role tenant_role
        ON tenant_role.id = tenant_user_role.role_id
    WHERE tenant_user.tenant_id = CAST(:tenant_id AS uuid)
      AND tenant_user.user_id = CAST(:user_id AS uuid)
      AND tenant_user.status = 'active'
)
SELECT
    task.id::text AS id,
    task.app_id::text AS app_id,
    task.title,
    task.description,
    task.status,
    task.due_at::text AS due_at,
    task.visibility,
    count(DISTINCT material.id)::bigint AS material_count,
    count(DISTINCT quiz.id)::bigint AS quiz_count,
    progress.status AS progress_status,
    progress.progress_percent,
    progress.qa_count,
    progress.citation_click_count,
    progress.quiz_attempt_count,
    progress.started_at::text AS started_at,
    progress.completed_at::text AS completed_at,
    progress.last_activity_at::text AS last_activity_at,
    task.created_at::text AS created_at,
    task.updated_at::text AS updated_at
FROM training_task task
LEFT JOIN training_task_material material ON material.task_id = task.id
LEFT JOIN training_quiz quiz
    ON quiz.task_id = task.id
   AND (:enforce_visible = false OR quiz.status = 'published')
LEFT JOIN training_learning_progress progress
    ON progress.task_id = task.id
   AND progress.user_id = CAST(:user_id AS uuid)
WHERE task.tenant_id = CAST(:tenant_id AS uuid)
  AND (CAST(:task_id AS uuid) IS NULL OR task.id = CAST(:task_id AS uuid))
  AND (
    :enforce_visible = false
    OR (
        task.status = 'published'
        AND (
            task.owner_id = CAST(:user_id AS uuid)
            OR task.visibility = 'tenant'
            OR EXISTS (
                SELECT 1
                FROM training_task_visible_role visible_role
                WHERE visible_role.task_id = task.id
                  AND visible_role.role_id IN (SELECT id FROM user_roles)
            )
        )
    )
  )
GROUP BY task.id, progress.id
ORDER BY task.due_at ASC NULLS LAST, task.updated_at DESC
"""

QUIZ_ATTEMPT_SQL = """
SELECT
    id::text AS id,
    task_id::text AS task_id,
    quiz_id::text AS quiz_id,
    user_id::text AS user_id,
    status,
    score,
    max_score,
    passed,
    started_at::text AS started_at,
    submitted_at::text AS submitted_at
FROM training_quiz_attempt
WHERE tenant_id = CAST(:tenant_id AS uuid)
  AND user_id = CAST(:user_id AS uuid)
"""

QUIZ_ATTEMPT_BY_ID_SQL = """
SELECT
    id::text AS id,
    task_id::text AS task_id,
    quiz_id::text AS quiz_id,
    user_id::text AS user_id,
    status,
    score,
    max_score,
    passed,
    started_at::text AS started_at,
    submitted_at::text AS submitted_at
FROM training_quiz_attempt
WHERE tenant_id = CAST(:tenant_id AS uuid)
  AND id = CAST(:attempt_id AS uuid)
"""

NOTIFICATION_SQL = """
SELECT
    notification.id::text AS id,
    notification.task_id::text AS task_id,
    task.title AS task_title,
    notification.channel,
    notification.status,
    notification.scheduled_at::text AS scheduled_at,
    notification.sent_at::text AS sent_at,
    notification.read_at::text AS read_at,
    notification.metadata
FROM training_notification_status notification
JOIN training_task task ON task.id = notification.task_id
WHERE notification.tenant_id = CAST(:tenant_id AS uuid)
  AND notification.user_id = CAST(:user_id AS uuid)
"""

LEARNING_RECORD_SQL = """
WITH user_roles AS (
    SELECT tenant_role.id
    FROM sys_tenant_user tenant_user
    JOIN sys_tenant_user_role tenant_user_role
        ON tenant_user_role.tenant_user_id = tenant_user.id
    JOIN sys_tenant_role tenant_role
        ON tenant_role.id = tenant_user_role.role_id
    WHERE tenant_user.tenant_id = CAST(:tenant_id AS uuid)
      AND tenant_user.user_id = CAST(:user_id AS uuid)
      AND tenant_user.status = 'active'
),
visible_tasks AS (
    SELECT task.*
    FROM training_task task
    WHERE task.tenant_id = CAST(:tenant_id AS uuid)
      AND task.status = 'published'
      AND (
        task.owner_id = CAST(:user_id AS uuid)
        OR task.visibility = 'tenant'
        OR EXISTS (
            SELECT 1
            FROM training_task_visible_role visible_role
            WHERE visible_role.task_id = task.id
              AND visible_role.role_id IN (SELECT id FROM user_roles)
        )
      )
)
SELECT
    task.id::text AS task_id,
    task.title AS task_title,
    task.due_at::text AS due_at,
    COALESCE(progress.status, 'not_started') AS status,
    COALESCE(progress.progress_percent, 0) AS progress_percent,
    COALESCE(progress.qa_count, 0) AS qa_count,
    COALESCE(progress.citation_click_count, 0) AS citation_click_count,
    COALESCE(progress.quiz_attempt_count, 0) AS quiz_attempt_count,
    best_attempt.best_score,
    COALESCE(best_attempt.passed, false) AS passed,
    COALESCE(weak_points.weak_points, '{}'::text[]) AS weak_points,
    progress.started_at::text AS started_at,
    progress.completed_at::text AS completed_at,
    progress.last_activity_at::text AS last_activity_at
FROM visible_tasks task
LEFT JOIN training_learning_progress progress
    ON progress.task_id = task.id
   AND progress.user_id = CAST(:user_id AS uuid)
LEFT JOIN LATERAL (
    SELECT
        max(score) AS best_score,
        bool_or(passed) AS passed
    FROM training_quiz_attempt attempt
    WHERE attempt.task_id = task.id
      AND attempt.user_id = CAST(:user_id AS uuid)
      AND attempt.status = 'submitted'
) best_attempt ON true
LEFT JOIN LATERAL (
    SELECT array_remove(array_agg(DISTINCT weak_point.weak_point), NULL)::text[]
        AS weak_points
    FROM training_weak_point weak_point
    WHERE weak_point.task_id = task.id
      AND weak_point.user_id = CAST(:user_id AS uuid)
) weak_points ON true
ORDER BY task.due_at ASC NULLS LAST, task.updated_at DESC
"""

TENANT_LEARNING_RECORD_SQL = """
SELECT
    tenant_user.user_id::text AS user_id,
    tenant_user.display_name,
    count(progress.task_id)::bigint AS assigned_count,
    count(progress.task_id) FILTER (WHERE progress.status = 'completed')::bigint
        AS completed_count,
    COALESCE(round(avg(progress.progress_percent)), 0)::int AS average_progress,
    COALESCE(sum(progress.qa_count), 0)::bigint AS qa_count,
    COALESCE(sum(progress.quiz_attempt_count), 0)::bigint AS quiz_attempt_count,
    count(DISTINCT attempt.id) FILTER (WHERE attempt.passed = true)::bigint
        AS passed_quiz_count,
    COALESCE(array_remove(array_agg(DISTINCT weak_point.weak_point), NULL), '{}'::text[])
        AS weak_points
FROM sys_tenant_user tenant_user
LEFT JOIN training_learning_progress progress
    ON progress.tenant_id = tenant_user.tenant_id
   AND progress.user_id = tenant_user.user_id
LEFT JOIN training_quiz_attempt attempt
    ON attempt.tenant_id = tenant_user.tenant_id
   AND attempt.user_id = tenant_user.user_id
   AND attempt.status = 'submitted'
LEFT JOIN training_weak_point weak_point
    ON weak_point.tenant_id = tenant_user.tenant_id
   AND weak_point.user_id = tenant_user.user_id
WHERE tenant_user.tenant_id = CAST(:tenant_id AS uuid)
  AND tenant_user.status = 'active'
GROUP BY tenant_user.user_id, tenant_user.display_name
ORDER BY average_progress ASC, tenant_user.display_name ASC
"""


def _app_from_row(row: Mapping[str, Any]) -> AppSummary:
    app: AppSummary = AppSummary.model_validate(
        {
            **dict(row),
            "brand_config": json_object(row["brand_config"]),
            "default_config": json_object(row["default_config"]),
        }
    )
    return app


def _release_from_row(row: Mapping[str, Any]) -> AppReleaseSummary:
    release: AppReleaseSummary = AppReleaseSummary.model_validate(
        {
            **dict(row),
            "config_snapshot": json_object(row["config_snapshot"]),
        }
    )
    return release


def _task_from_row(row: Mapping[str, Any]) -> TrainingTaskSummary:
    task: TrainingTaskSummary = TrainingTaskSummary(
        id=str(row["id"]),
        app_id=_optional_str(row.get("app_id")),
        title=str(row["title"]),
        description=_optional_str(row.get("description")),
        status=str(row["status"]),
        due_at=_optional_str(row.get("due_at")),
        visibility=str(row["visibility"]),
        material_count=int(row["material_count"] or 0),
        quiz_count=int(row["quiz_count"] or 0),
        progress=LearningProgress(
            status=str(row.get("progress_status") or "not_started"),
            progress_percent=int(row.get("progress_percent") or 0),
            qa_count=int(row.get("qa_count") or 0),
            citation_click_count=int(row.get("citation_click_count") or 0),
            quiz_attempt_count=int(row.get("quiz_attempt_count") or 0),
            started_at=_optional_str(row.get("started_at")),
            completed_at=_optional_str(row.get("completed_at")),
            last_activity_at=_optional_str(row.get("last_activity_at")),
        ),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )
    return task


def _quiz_summary_from_row(row: Mapping[str, Any]) -> QuizSummary:
    quiz: QuizSummary = QuizSummary.model_validate(dict(row))
    return quiz


def _private_question_from_row(row: Mapping[str, Any]) -> QuizQuestionPrivate:
    question: QuizQuestionPrivate = QuizQuestionPrivate.model_validate(
        {
            **dict(row),
            "options": _json_list(row["options"]),
            "correct_answer": _string_list(row["correct_answer"]),
            "citation_refs": _json_list(row["citation_refs"]),
        }
    )
    return question


def _attempt_from_row(row: Mapping[str, Any]) -> QuizAttemptSummary:
    attempt: QuizAttemptSummary = QuizAttemptSummary.model_validate(dict(row))
    return attempt


def _notification_from_row(row: Mapping[str, Any]) -> NotificationStatus:
    notification: NotificationStatus = NotificationStatus.model_validate(
        {**dict(row), "metadata": json_object(row["metadata"])}
    )
    return notification


def _learning_record_from_row(row: Mapping[str, Any]) -> LearningRecord:
    record: LearningRecord = LearningRecord.model_validate(
        {**dict(row), "weak_points": _string_list(row["weak_points"])}
    )
    return record


def _tenant_learning_record_from_row(row: Mapping[str, Any]) -> TenantLearningRecord:
    record: TenantLearningRecord = TenantLearningRecord.model_validate(
        {**dict(row), "weak_points": _string_list(row["weak_points"])}
    )
    return record


def _json_list(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if isinstance(value, str):
        decoded = json.loads(value)
        if isinstance(decoded, list):
            return [item for item in decoded if isinstance(item, dict)]
    return []


def _string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    if isinstance(value, str):
        decoded = json.loads(value)
        if isinstance(decoded, list):
            return [str(item) for item in decoded]
    return []


def _optional_str(value: object) -> str | None:
    return str(value) if value is not None else None
