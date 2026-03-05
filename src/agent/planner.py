import json
from typing import List, Optional
from dataclasses import dataclass
from llm.ollama_client import OllamaClient

@dataclass
class PlanStep:
    description: str
    tool_name: Optional[str] = None
    parameters: dict = None
    depends_on: List[int] = None

class TaskPlan:
    def __init__(self, steps: List[PlanStep], reasoning: str):
        self.steps = steps
        self.reasoning = reasoning

class TaskPlanner:
    def __init__(self, llm: OllamaClient):
        self.llm = llm
        
    async def create_plan(self, task: str) -> TaskPlan:
        """Create execution plan for task"""
        
        planning_prompt = f"""
You are an expert task planner. Break down the following task into clear, executable steps.

Available Tools:
- PythonExecuteTool: Execute Python code
- BashExecuteTool: Execute shell commands
- FileReadTool: Read files
- FileWriteTool: Write files
- WebFetchTool: Fetch web pages
- WebSearchTool: Search the web

Task: {task}

Create a step-by-step plan. For each step, specify:
1. Description of what to do
2. Which tool to use (or null if using LLM reasoning)
3. Required parameters

Respond in JSON format:
{{
    "reasoning": "Brief explanation of approach",
    "steps": [
        {{
            "description": "Step description",
            "tool_name": "ToolName or null",
            "parameters": {{}},
            "depends_on": []
        }}
    ]
}}
"""
        
        # Use structured model for planning if available
        response = await self.llm.generate(
            prompt=planning_prompt,
            temperature=0.2  # Low temp for consistent planning
        )
        
        try:
            # Extract JSON from response
            json_start = response.find('{')
            json_end = response.rfind('}') + 1
            plan_data = json.loads(response[json_start:json_end])
            
            steps = [
                PlanStep(
                    description=s['description'],
                    tool_name=s.get('tool_name'),
                    parameters=s.get('parameters', {}),
                    depends_on=s.get('depends_on', [])
                )
                for s in plan_data['steps']
            ]
            
            return TaskPlan(steps=steps, reasoning=plan_data['reasoning'])
            
        except json.JSONDecodeError:
            # Fallback: Create simple single-step plan
            return TaskPlan(
                steps=[PlanStep(description=task, tool_name=None, parameters={})],
                reasoning="Direct execution"
            )
