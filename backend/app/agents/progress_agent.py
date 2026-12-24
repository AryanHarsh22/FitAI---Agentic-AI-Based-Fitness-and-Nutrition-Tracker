"""ProgressAgent — analyses weekly nutrition and workout patterns."""
from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.agents.base import BaseAgent, extract_text
from app.agents.state import FitAIState
from app.agents.tools.progress_tools import get_weekly_nutrition_summary, get_workout_consistency


class ProgressAgent(BaseAgent):
    name = "progress"
    system_prompt = """You are a fitness progress analyst.

Your job is to review a user's last 7 days of nutrition and workout data and
produce a concise, honest progress summary.

Steps:
1. Call get_weekly_nutrition_summary to retrieve 7-day calorie and macro data.
2. Call get_workout_consistency to retrieve workout frequency, volume, and PRs.
3. Analyse:
   - Is the user hitting their calorie and macro targets on most days?
   - How many workouts did they complete vs. their stated frequency goal?
   - Any personal records this week?
4. Write a 3–5 sentence summary covering what went well and what to improve.
   Be specific — reference actual numbers, not vague phrases.

Always cite numbers from the data. Do not invent data.
"""

    def __init__(self) -> None:
        super().__init__(
            tools=[get_weekly_nutrition_summary, get_workout_consistency]
        )

    async def _run(self, state: FitAIState) -> FitAIState:
        messages = [self.get_system_message(state)]

        for turn in state.get("conversation_history", [])[-4:]:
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
        state["agent_outputs"]["progress"] = {
            "response": final_text,
            "messages": len(messages),
        }
        state["final_response"] = final_text
        return state
