from __future__ import annotations

import logging

from strands import Agent, tool
from strands.models import BedrockModel

from .aws_clients import session
from .config import settings
from .prompts import load_prompt
from .tools import (
    get_overdue_tasks,
    get_project_tasks,
    get_task_details,
    get_team_progress,
    search_project_knowledge,
)

logger = logging.getLogger(__name__)


def _model(model_id: str) -> BedrockModel:
    return BedrockModel(
        boto_session=session(),
        model_id=model_id,
        temperature=0.2,
        max_tokens=4096,
    )


def build_supervisor(language: str) -> Agent:
    """Build Supervisor with Knowledge and Project Data agents as tools.

    Specialist agents are created fresh on every delegation so conversation
    history from a previous request cannot leak into the next one.
    """

    @tool
    def ask_knowledge_agent(request: str) -> str:
        """Delegate a project-document question to the Knowledge Agent.

        Use for project overview, development rules, testing guidelines,
        offshore SOP, escalation rules, and weekly-report format rules.

        Args:
            request: Specific question for the Knowledge Agent, including
                what rule or process evidence is needed.
        """
        logger.info("DELEGATE agent=knowledge request=%r", request)
        agent = Agent(
            model=_model(settings.specialist_model_id),
            system_prompt=load_prompt("knowledge", language=language),
            tools=[search_project_knowledge],
            callback_handler=None,
        )
        return str(agent(request))

    @tool
    def ask_project_data_agent(request: str) -> str:
        """Delegate a task-data question to the Project Data Agent.

        Use for task lists, deadlines, progress, overdue tasks, team
        progress, blockers, and delay-risk data from Lambda.

        Args:
            request: Specific data request, for example "weekly summary,
                overdue tasks, high-risk tasks, blockers and dependencies".
        """
        logger.info("DELEGATE agent=project_data request=%r", request)
        agent = Agent(
            model=_model(settings.specialist_model_id),
            system_prompt=load_prompt("project_data", language=language),
            tools=[
                get_project_tasks,
                get_task_details,
                get_team_progress,
                get_overdue_tasks,
            ],
            callback_handler=None,
        )
        return str(agent(request))

    return Agent(
        model=_model(settings.supervisor_model_id),
        system_prompt=load_prompt("supervisor", language=language),
        tools=[ask_knowledge_agent, ask_project_data_agent],
        callback_handler=None,
    )
