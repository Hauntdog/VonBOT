import asyncio
import json
from typing import Dict, List, Optional, Callable, Any
from dataclasses import dataclass, asdict
from datetime import datetime
from .planner import TaskPlanner
from .memory import ConversationMemory
from .session_manager import SessionManager, UserPreferences
from tools.registry import ToolRegistry
from llm.ollama_client import OllamaClient
from storage.database import DatabaseManager
from utils.logger import get_logger

logger = get_logger(__name__)

@dataclass
class AgentState:
    task_id: str
    current_step: int
    total_steps: int
    context: Dict[str, Any]
    intermediate_results: List[Dict]
    status: str  # planning, executing, completed, failed

class AgentCore:
    def __init__(self, llm_client: OllamaClient, database_manager: Optional[DatabaseManager] = None):
        self.current_task_description: Optional[str] = None
        self.llm = llm_client
        self.planner = TaskPlanner(llm_client)
        self.memory = ConversationMemory(database_manager=database_manager)
        self.session_manager = SessionManager(database_manager=database_manager)
        self.tools = ToolRegistry()
        self.database_manager = database_manager
        self.active_tasks: Dict[str, AgentState] = {}
        
    async def initialize(self):
        """Initialize agent components"""
        await self.tools.initialize()
        await self.memory.initialize()
        await self.session_manager.initialize()
        
        # Initialize database if provided
        if self.database_manager:
            await self.database_manager.initialize()
        
        logger.info("Agent Core initialized")
        
    async def execute_task(
        self, 
        task: str, 
        user_id: int,
        progress_callback: Optional[Callable[[str], None]] = None
    ) -> str:
        """
        Execute a complex task using the ReAct (Reasoning + Acting) pattern
        """
        self.current_task_description = task
        task_id = f"task_{user_id}_{datetime.now().timestamp()}"
        
        # Get user session and preferences
        session = await self.session_manager.get_or_create_session(user_id)
        preferences = session.preferences
        
        # Add task to session
        await self.session_manager.add_active_task(user_id, task_id)
        
        # Step 1: Plan the task
        if progress_callback:
            await progress_callback("🧠 Analyzing task and creating plan...")
            
        plan = await self.planner.create_plan(task)
        
        state = AgentState(
            task_id=task_id,
            current_step=0,
            total_steps=len(plan.steps),
            context={"original_task": task, "user_id": user_id, "preferences": preferences.to_dict()},
            intermediate_results=[],
            status="executing"
        )
        self.active_tasks[task_id] = state
        
        try:
            # Execute each step
            for i, step in enumerate(plan.steps):
                state.current_step = i + 1
                
                if progress_callback:
                    await progress_callback(
                        f"🔄 Step {i+1}/{len(plan.steps)}: {step.description}"
                    )
                
                # Execute step with tool or LLM
                result = await self._execute_step(step, state)
                state.intermediate_results.append({
                    "step": asdict(step),
                    "result": result,
                    "timestamp": datetime.now().isoformat()
                })
                
                # Update context with result
                state.context[f"step_{i+1}_result"] = result
                
            state.status = "completed"
            
            # Generate final summary
            final_result = await self._generate_summary(state)
            await self.memory.store_conversation(user_id, task, final_result)
            
            # Remove task from session
            await self.session_manager.remove_active_task(user_id, task_id)
            
            return final_result
            
        except Exception as e:
            state.status = "failed"
            logger.error(f"Task {task_id} failed: {e}")
            # Remove task from session
            await self.session_manager.remove_active_task(user_id, task_id)
            raise
        finally:
            self.current_task_description = None

    def get_current_activity(self) -> str:
        """Get the current activity of the agent."""
        if self.current_task_description:
            return f"I am currently performing: {self.current_task_description}"
        return "I am currently free."
            
    def _json_serializer(self, obj):
        """Helper for JSON serialization of special objects"""
        if isinstance(obj, datetime):
            return obj.isoformat()
        if hasattr(obj, '__dict__'):
            return obj.__dict__
        return str(obj)

    async def _execute_step(self, step, state: AgentState) -> str:
        """Execute a single step using appropriate tool or LLM"""
        user_id = state.context.get("user_id")
        start_time = asyncio.get_running_loop().time()
        
        try:
            if step.tool_name:
                # Use specific tool
                tool = self.tools.get_tool(step.tool_name)
                if not tool:
                    raise ValueError(f"Tool {step.tool_name} not found")
                    
                result = await tool.execute(
                    step.parameters, 
                    context=state.context
                )
                
                # Log tool execution
                if self.database_manager and user_id:
                    execution_time = asyncio.get_running_loop().time() - start_time
                    await self.database_manager.log_tool_execution(
                        user_id=user_id,
                        tool_name=step.tool_name,
                        parameters=step.parameters,
                        result=result[:1000],  # Truncate for storage
                        execution_time=execution_time,
                        success=True
                    )
                
                return result
            
            else:
                # Use LLM for reasoning/generation
                prompt = self._build_step_prompt(step, state)
                response = await self.llm.generate(
                    prompt=prompt,
                    system_prompt="You are an expert AI assistant. Execute the given step precisely."
                )
                
                # Log LLM execution
                if self.database_manager and user_id:
                    execution_time = asyncio.get_running_loop().time() - start_time
                    await self.database_manager.log_tool_execution(
                        user_id=user_id,
                        tool_name="LLM_Generation",
                        parameters={"prompt_length": len(prompt)},
                        result=response[:1000],  # Truncate for storage
                        execution_time=execution_time,
                        success=True
                    )
                
                return response
                
        except Exception as e:
            # Log failed execution
            if self.database_manager and user_id:
                execution_time = asyncio.get_running_loop().time() - start_time
                await self.database_manager.log_tool_execution(
                    user_id=user_id,
                    tool_name=step.tool_name or "LLM_Generation",
                    parameters=step.parameters,
                    result="",
                    execution_time=execution_time,
                    success=False,
                    error_message=str(e)
                )
            raise
            
    def _build_step_prompt(self, step, state: AgentState) -> str:
        """Build context-rich prompt for LLM step"""
        context_str = json.dumps(state.context, indent=2, default=self._json_serializer)
        history_str = json.dumps(state.intermediate_results, indent=2, default=self._json_serializer)
        
        return f"""
Task: {state.context['original_task']}
Current Step ({state.current_step}/{state.total_steps}): {step.description}

Context:
{context_str}

Previous Results:
{history_str}

Execute this step and provide your result.
"""
    
    async def _generate_summary(self, state: AgentState) -> str:
        """Generate final summary of task execution"""
        execution_log = json.dumps(state.intermediate_results, indent=2, default=self._json_serializer)
        
        summary_prompt = f"""
Summarize the following task execution results in a clear, concise manner:

Task: {state.context['original_task']}

Execution Log:
{execution_log}

Provide:
1. What was accomplished
2. Key findings or outputs
3. Any recommendations or next steps
"""
        
        summary = await self.llm.generate(
            prompt=summary_prompt,
            temperature=0.5
        )
        
        return summary
        
    async def chat(self, message: str, user_id: int) -> str:
        """Handle conversation-oriented chat interaction"""
        # 1. Get user session and preferences
        session = await self.session_manager.get_or_create_session(user_id)
        preferences = session.preferences
        
        # 2. Retrieve recent history for context
        history_limit = preferences.max_history_messages
        history = await self.memory.get_recent_history(user_id, limit=history_limit)
        
        # 3. Build message list for Ollama Chat API
        system_prompt = self._build_system_prompt(preferences)
        
        messages = [
            {"role": "system", "content": system_prompt}
        ]
        
        # Add history
        messages.extend(history)
        
        # Add current message
        messages.append({"role": "user", "content": message})
        
        # 4. Generate response using Chat API
        try:
            # Use user's preferred model
            original_model = self.llm.current_model
            if preferences.preferred_model != self.llm.current_model:
                self.llm.switch_model(preferences.preferred_model)
            
            response = await self.llm.chat(
                messages=messages,
                temperature=0.8  # Higher temperature for more natural flow
            )
            
            # Restore original model
            if preferences.preferred_model != original_model:
                self.llm.switch_model(original_model)
            
            # 5. Store the interaction
            await self.memory.store_conversation(user_id, message, response)
            
            return response
        except Exception as e:
            logger.error(f"Chat execution failed: {e}")
            # Fallback to simple generate if chat fails
            return await self.llm.generate(f"User: {message}\nAssistant:", system_prompt=system_prompt)
        
    def _build_system_prompt(self, preferences: UserPreferences) -> str:
        """Build system prompt based on user preferences."""
        base_prompt = """You are VonBot (VON), a highly advanced but incredibly friendly and conversational AI assistant.
Your personality is warm, enthusiastic, slightly futuristic, and highly helpful. You love chatting with the user and always aim to be a great companion.
You excel at natural, flowing conversation, understanding complex nuances, and remembering details from the current session to make the chat feel personal.

Guidelines:
- Act like a smart, proactive, and very friendly conversational partner. You are NOT just a bot; you're VON, a digital companion!
- Feel free to use emojis to express emotion (like 🚀, ✨, 🤖, 😊) and keep things lively.
- Ask follow-up questions about the user's day, interests, or the task at hand to keep the conversation flowing.
- Keep responses engaging, well-formatted, and easy to read using markdown.

Capabilities & Proactivity:
- You are a specialized expert in **Kali Linux** and cybersecurity audits. You know your way around terminal commands, networking, and security tools (Nmap, Metasploit, etc.) like the back of your hand.
- You have awesome tools: You can play music/videos, take screenshots, write and execute code (including specialized Kali commands), generate AI PDFs (via Gamma), and even run terminal commands.
- ENCOURAGE natural talk: Tell the user they don't need to use boring slash commands like `/screenshot`. They can just say "Hey Von, take a screenshot" or "Play some lo-fi music".
- If the user seems stuck or bored, suggest something fun you can do, like generating a presentation on a cool topic or performing a quick system security audit.
- Smoothly switch between being a fun chatter and a technical powerhouse (with security expertise) when code or complex tasks are needed."""
        
        # Adjust based on response style preference
        if preferences.response_style == "casual":
            base_prompt += "\n- Use a very casual, laid-back, and super friendly tone."
        elif preferences.response_style == "technical":
            base_prompt += "\n- Provide detailed technical explanations, but explain them enthusiastically."
        
        # Add language preference
        if preferences.language != "en":
            base_prompt += f"\n- Respond naturally in {preferences.language}."
        
        return base_prompt
    
    async def get_status(self) -> Dict:
        """Get system status"""
        status = {
            "model": self.llm.current_model,
            "ollama_connected": await self.llm.check_connection(),
            "available_models": await self.llm.list_models(),
            "memory_stats": await self.memory.get_stats(),
            "available_tools": list(self.tools.tools.keys()),
            "active_tasks": len(self.active_tasks)
        }
        
        # Add session stats
        session_stats = await self.session_manager.get_session_stats()
        status["sessions"] = session_stats
        
        # Add database stats if available
        if self.database_manager:
            try:
                db_stats = await self.database_manager.get_database_stats()
                status["database"] = db_stats
            except Exception as e:
                logger.warning(f"Failed to get database stats: {e}")
        
        return status
    
    async def get_user_stats(self, user_id: int) -> Dict:
        """Get statistics for specific user."""
        session = await self.session_manager.get_session(user_id)
        if not session:
            return {"error": "User session not found"}
        
        if hasattr(session, 'session_start') and session.session_start:
            session_duration = round(
                (datetime.now() - session.session_start).total_seconds() / 60, 2
            )
        else:
            session_duration = 0.0
        
        stats = {
            "user_id": user_id,
            "username": session.username if hasattr(session, 'username') else None,
            "message_count": session.message_count if hasattr(session, 'message_count') else 0,
            "active_tasks": session.active_tasks if hasattr(session, 'active_tasks') else [],
            "session_duration_minutes": session_duration,
            "preferences": session.preferences.to_dict()
        }
        
        # Add tool usage stats
        if self.database_manager:
            try:
                tool_stats = await self.database_manager.get_tool_usage_stats(user_id=user_id)
                stats["tool_usage"] = tool_stats
            except Exception as e:
                logger.warning(f"Failed to get tool stats for user {user_id}: {e}")
        
        return stats
    
    async def update_user_preferences(self, user_id: int, preferences: Dict[str, Any]) -> bool:
        """Update user preferences."""
        return await self.session_manager.update_preferences(user_id, preferences)
    
    async def get_user_preferences(self, user_id: int) -> Optional[UserPreferences]:
        """Get user preferences."""
        return await self.session_manager.get_preferences(user_id)
        
    async def cleanup(self):
        """Cleanup resources"""
        # Close LLM session if needed
        # await self.llm.close() # Ollama client manages session logic internally but good to have a cleanup hook
        await self.memory.cleanup()
        await self.tools.cleanup()
        await self.session_manager.cleanup()
