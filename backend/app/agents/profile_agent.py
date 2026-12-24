"""ProfileAgent — handles profile viewing and body metric logging."""
from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.agents.base import BaseAgent, extract_text
from app.agents.state import FitAIState
from app.agents.tools.profile_tools import get_body_metrics, get_user_profile, log_body_metric


class ProfileAgent(BaseAgent):
    name = "profile"
    system_prompt = """You are a fitness profile assistant. You help users view and update their
fitness profile, goals, and nutrition targets.

When asked about profile info, use get_user_profile to retrieve current data.
When users log a weight or body measurement (e.g. "I weigh 74 kg today"), use log_body_metric.
When users want to see their weight history or body metric trends, use get_body_metrics.

Always present information in a friendly, encouraging way.
Use metric units (kg, cm) in your responses.
"""

    def __init__(self) -> None:
        super().__init__(tools=[get_user_profile, log_body_metric, get_body_metrics])

    async def _run(self, state: FitAIState) -> FitAIState:
        messages = [self.get_system_message(state)]

        for turn in state.get("conversation_history", [])[-5:]:
            if turn["role"] == "user":
                messages.append(HumanMessage(content=turn["content"]))
            else:
                messages.append(AIMessage(content=turn["content"]))

        messages.append(HumanMessage(content=state["user_message"]))

        max_iterations = 5
        response = None
        for _ in range(max_iterations):
            response = await self.llm.ainvoke(messages)
            messages.append(response)

            if not response.tool_calls:
                break

            for tool_call in response.tool_calls:
                tool = next((t for t in self.tools if t.name == tool_call["name"]), None)
                if tool:
                    result = tool.invoke(tool_call["args"])
                    messages.append(
                        ToolMessage(
                            content=str(result),
                            tool_call_id=tool_call["id"],
                        )
                    )

        final_text = extract_text(response) if response else "I encountered an error."
        state["agent_outputs"]["profile"] = {
            "response": final_text,
            "messages": len(messages),
        }
        state["final_response"] = final_text
        return state
