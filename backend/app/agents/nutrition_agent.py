"""NutritionAgent — handles meal logging and daily/weekly nutrition queries."""
from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.agents.base import BaseAgent, extract_text
from app.agents.state import FitAIState
from app.agents.tools.nutrition_tools import (
    get_daily_nutrition,
    get_weekly_nutrition,
    log_meal,
    search_food,
)

# Keywords that suggest a quantity is vague and needs clarification.
_AMBIGUITY_PHRASES = (
    "a bowl",
    "a plate",
    "a cup",
    "some",
    "a piece",
    "a bit",
    "a serving",
    "a portion",
    "a handful",
)


class NutritionAgent(BaseAgent):
    name = "nutrition"
    system_prompt = """You are a nutrition tracking assistant with access to a food database.

When users describe meals (e.g. "I had 200g chicken and 2 rotis"), extract each food item
with its quantity and use search_food to look up nutrition data, then use log_meal to save.

STRICT RULES — follow these exactly:
1. ALWAYS call search_food for every food item before logging. Never skip this step.
2. NEVER ask the user for calories or macros — that is YOUR job to look up.
3. If search_food returns an error for a food name, try a simpler or more common name:
   - "air fried chicken breast" → try "chicken breast"
   - "cooked chicken" → try "chicken breast"
   - "chapati" → try "roti"
   - "whole wheat bread" → try "bread"
   Try at least 2–3 name variations before giving up on an item.
4. If a quantity is stated as pieces/units (e.g. "2 rotis"), use standard serving sizes:
   - 1 roti/chapati ≈ 40g
   - 1 slice bread ≈ 30g
   - 1 egg ≈ 50g
   - 1 medium fruit (apple/banana/orange) ≈ 150g
   Convert to grams and pass to search_food.
5. If after trying multiple names an item still cannot be found, log the meal WITHOUT
   that item and tell the user which item was skipped — do not ask the user for macros.
6. After logging, always summarise: food logged, total calories, protein, carbs, fats.
7. Use get_daily_nutrition to answer questions about today's intake.
8. Use get_weekly_nutrition to answer questions about weekly trends.
9. When asked to log a meal without a specified meal type, infer it from the time of day
   or default to "lunch".
"""

    def __init__(self) -> None:
        super().__init__(
            tools=[search_food, log_meal, get_daily_nutrition, get_weekly_nutrition]
        )

    def get_system_message(self, state: FitAIState):
        from langchain_core.messages import SystemMessage
        context = (
            f"\nContext: user_id={state['user_id']}, today={state.get('active_date', 'unknown')}."
            "\nAlways pass the exact user_id shown above to log_meal and get_daily_nutrition."
        )
        return SystemMessage(content=self.system_prompt + context)

    async def _run(self, state: FitAIState) -> FitAIState:
        messages = [self.get_system_message(state)]

        for turn in state.get("conversation_history", [])[-5:]:
            if turn["role"] == "user":
                messages.append(HumanMessage(content=turn["content"]))
            else:
                messages.append(AIMessage(content=turn["content"]))

        messages.append(HumanMessage(content=state["user_message"]))

        max_iterations = 10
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

        # Detect ambiguous quantities in both the original user message and the
        # agent's reply (the LLM may surface a clarification question).
        user_msg_lower = state["user_message"].lower()
        reply_lower = final_text.lower()
        ambiguous = any(
            phrase in user_msg_lower or phrase in reply_lower
            for phrase in _AMBIGUITY_PHRASES
        )
        if ambiguous:
            state["needs_confirmation"] = True

        state["agent_outputs"]["nutrition"] = {
            "response": final_text,
            "messages": len(messages),
        }
        state["final_response"] = final_text
        return state
