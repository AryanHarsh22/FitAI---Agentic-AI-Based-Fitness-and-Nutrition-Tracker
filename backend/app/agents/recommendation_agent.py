"""RecommendationAgent — synthesises agent outputs into actionable recommendations."""
from __future__ import annotations

import json

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.agents.base import BaseAgent, extract_text
from app.agents.state import FitAIState
from app.agents.tools.progress_tools import save_ai_insight


class RecommendationAgent(BaseAgent):
    name = "recommendation"
    system_prompt = """You are a fitness recommendation engine.

You receive a JSON snapshot of what other agents found out about the user this week.
Your job is to produce 3–5 concrete, actionable recommendations.

Format your response as a numbered list.  Each item must:
- Reference a specific finding (a number or observed pattern).
- Give a clear, concrete action the user can take next week.
- Be encouraging but honest — don't sugarcoat under-performance.

After composing the list, call save_ai_insight to persist the recommendations.
Pass the full numbered list as the ``content`` argument and
"progress,recommendation" as ``agents_used``.

Do not make up data.  Only reference information present in the agent_outputs snapshot.
"""

    def __init__(self) -> None:
        super().__init__(tools=[save_ai_insight])

    async def _run(self, state: FitAIState) -> FitAIState:
        # Build a compact JSON snapshot of what prior agents produced
        snapshot = json.dumps(state.get("agent_outputs", {}), indent=2, default=str)
        user_msg = (
            f"User ID: {state['user_id']}\n\n"
            f"Agent outputs this turn:\n{snapshot}\n\n"
            f"Original user message: {state.get('user_message', '')}"
        )

        messages = [self.get_system_message(state), HumanMessage(content=user_msg)]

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
        state["agent_outputs"]["recommendation"] = {
            "response": final_text,
            "messages": len(messages),
        }
        state["final_response"] = final_text
        return state
