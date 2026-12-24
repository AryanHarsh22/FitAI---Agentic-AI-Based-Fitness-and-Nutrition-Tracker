"""WorkoutAgent — handles workout session logging and history queries."""
from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.agents.base import BaseAgent, extract_text
from app.agents.state import FitAIState
from app.agents.tools.workout_tools import (
    get_exercise_history,
    get_workout_history,
    log_workout_session,
    search_exercise,
)


class WorkoutAgent(BaseAgent):
    name = "workout"
    system_prompt = """You are a workout tracking assistant.

When users describe workouts (e.g. "bench press 4x8 at 70kg"), parse:
- Exercise name → use search_exercise to find the matching exercise ID.
- Sets × reps × weight.
Then use log_workout_session to save the session.

After logging, always report:
- Total volume (sets × reps × weight sum) in kg.
- Any new personal records (is_pr = true).
- An encouraging message.

For history questions use get_workout_history (recent sessions) or
get_exercise_history (progress on a specific exercise).
"""

    def __init__(self) -> None:
        super().__init__(
            tools=[search_exercise, log_workout_session, get_workout_history, get_exercise_history]
        )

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
        state["agent_outputs"]["workout"] = {
            "response": final_text,
            "messages": len(messages),
        }
        state["final_response"] = final_text
        return state
