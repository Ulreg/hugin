from pydantic import BaseModel, Field

from .config import TierConfig
from .llm import OllamaClient
from .orchestration import ApprovalRequired, Orchestrator, ScopeEntry, Task


class SkillPlan(BaseModel):
    skill_names: list[str] = Field(min_length=1, max_length=3)


class PlanningAgent:
    def __init__(self, orchestrator: Orchestrator, client: OllamaClient, config: TierConfig):
        self.orchestrator = orchestrator
        self.client = client
        self.config = config

    def plan(
        self,
        intent: str,
        engagement_id: str,
        active_scopes: list[ScopeEntry],
        max_workers: int = 3,
    ) -> list[Task]:
        if not 1 <= max_workers <= 3:
            raise ValueError("max_workers must be between 1 and 3")

        approved_skills = [
            skill
            for skill in self.orchestrator.skills.all()
            if self.orchestrator.review_store.is_approved(skill.name)
        ]
        if not approved_skills:
            raise ApprovalRequired("no approved skills available")

        system = (
            "You are a planning agent. Select up to three approved skills for the intent. "
            "Return JSON only with skill_names."
        )
        user = (
            f"Intent: {intent}\n"
            f"Approved skills: {', '.join(skill.name for skill in approved_skills)}"
        )
        payload = self.client.chat(
            self.config,
            [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            response_schema=SkillPlan.model_json_schema(),
        )
        plan = SkillPlan.model_validate(payload)
        selected_names = set(plan.skill_names)
        selected_skills = [
            skill for skill in approved_skills if skill.name in selected_names
        ][:max_workers]
        if not selected_skills:
            raise ValueError("Planner selected no approved skills")

        return [
            self.orchestrator.plan_task(
                intent=intent,
                engagement_id=engagement_id,
                active_scopes=active_scopes,
                skill_name=skill.name,
            )
            for skill in selected_skills
        ]
