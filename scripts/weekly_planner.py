#!/usr/bin/env python3
"""
Weekly Motion Comic Content Planner
Breaks stories into 7 shorts, 2-3 medium, 1 long video with scheduling
"""

import yaml
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict
from loguru import logger

@dataclass
class ContentPiece:
    """Single piece of content (short/medium/long)"""
    type: str  # "short", "medium", "long"
    title: str
    duration_target: int  # seconds
    word_count_target: int
    beat_summary: str
    hook: str  # ≤5 second hook
    cliffhanger: str
    scheduled_datetime: str
    filename: str
    status: str = "planned"  # planned, scripted, rendered, uploaded, scheduled

@dataclass
class WeekPlan:
    """Complete week content plan"""
    story: str
    week_start: str
    timezone: str
    channel_name: str
    shorts_time: str
    medium_days: List[str]
    long_day: str
    pieces: List[ContentPiece]
    
class WeeklyPlanner:
    """Creates weekly content plans from story input"""
    
    def __init__(self, workspace_root: Path):
        self.workspace_root = workspace_root
        self.plans_dir = workspace_root / "data" / "plans"
        self.plans_dir.mkdir(parents=True, exist_ok=True)
        
    def parse_week_input(self, week_yaml: str) -> Dict:
        """Parse WEEK_PLAN YAML input"""
        try:
            data = yaml.safe_load(week_yaml)
            if "WEEK_PLAN" in data:
                return data["WEEK_PLAN"]
            return data
        except Exception as e:
            logger.error(f"Failed to parse week input: {e}")
            raise
    
    def break_story_into_beats(self, story: str) -> Dict[str, List[str]]:
        """Break story into 7 short beats, 2-3 medium chapters, 1 long recap"""
        
        # Story beat templates for different comic storylines
        story_templates = {
            "Final Crisis": {
                "shorts": [
                    "Darkseid's return threatens reality itself",
                    "Heroes fall to the Anti-Life Equation", 
                    "Superman confronts the dying New Gods",
                    "The Monitor's desperate last gambit",
                    "Batman's ultimate sacrifice revealed",
                    "The Miracle Machine's cosmic power",
                    "Reality reborn through hope and will"
                ],
                "medium": [
                    "Chapter 1: The Anti-Life Equation spreads across Earth",
                    "Chapter 2: Heroes unite for the final battle",
                    "Chapter 3: Superman's song saves the multiverse"
                ],
                "long": ["Complete Final Crisis analysis: Darkseid's fall, reality's rebirth"]
            }
        }
        
        # Use template if available, otherwise create generic breakdown
        if story in story_templates:
            return story_templates[story]
        else:
            # Generic story breakdown
            return {
                "shorts": [
                    f"{story}: The inciting incident begins",
                    f"{story}: Heroes discover the threat", 
                    f"{story}: First major confrontation",
                    f"{story}: Stakes escalate dramatically",
                    f"{story}: Heroes face their darkest hour",
                    f"{story}: The turning point arrives",
                    f"{story}: Final resolution and victory"
                ],
                "medium": [
                    f"{story} Chapter 1: Setup and escalation",
                    f"{story} Chapter 2: Conflict and resolution"
                ],
                "long": [f"Complete {story} analysis and breakdown"]
            }
    
    def create_hooks_and_cliffhangers(self, beat_summary: str, piece_type: str) -> tuple[str, str]:
        """Generate compelling hooks and cliffhangers for each piece"""
        
        # Extract key elements from beat summary
        story_elements = beat_summary.lower()
        
        # Hook templates (≤5 seconds)
        if "darkseid" in story_elements:
            hook = "The God of Evil has returned"
        elif "anti-life" in story_elements:
            hook = "Free will itself is under attack"
        elif "superman" in story_elements:
            hook = "Even Superman can't save us now"
        elif "batman" in story_elements:
            hook = "Batman's greatest sacrifice awaits"
        elif "final" in story_elements or "battle" in story_elements:
            hook = "This is the end of everything"
        else:
            hook = "Nothing will ever be the same"
        
        # Cliffhanger templates
        if piece_type == "short":
            cliffhangers = [
                "But that's just the beginning...",
                "What happens next will shock you",
                "The real threat hasn't revealed itself",
                "Tomorrow: everything changes",
                "Part 2 drops tomorrow!"
            ]
        else:
            cliffhangers = [
                "Subscribe for the complete breakdown",
                "The full analysis continues next time",
                "Don't miss what happens next",
                "This story gets even deeper"
            ]
        
        import random
        cliffhanger = random.choice(cliffhangers)
        
        return hook, cliffhanger
    
    def calculate_schedule(self, week_start: str, shorts_time: str, 
                          medium_days: List[str], long_day: str, timezone: str) -> List[str]:
        """Calculate exact datetime for each content piece"""
        
        from datetime import datetime
        # Using standard library instead of pytz for simplicity
        
        # Parse week start
        start_date = datetime.strptime(week_start, "%Y-%m-%d")
        
        schedule = []
        
        # 7 daily shorts
        for i in range(7):
            short_date = start_date + timedelta(days=i)
            hour, minute = map(int, shorts_time.split(":"))
            short_datetime = short_date.replace(hour=hour, minute=minute)
            schedule.append(short_datetime.isoformat())
        
        # Medium videos
        for medium_day in medium_days:
            day_name, time_str = medium_day.split()
            days_map = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}
            target_day = days_map[day_name]
            
            # Find the target day in this week
            medium_date = start_date
            while medium_date.weekday() != target_day:
                medium_date += timedelta(days=1)
            
            hour, minute = map(int, time_str.split(":"))
            medium_datetime = medium_date.replace(hour=hour, minute=minute)
            schedule.append(medium_datetime.isoformat())
        
        # Long video
        day_name, time_str = long_day.split()
        days_map = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}
        target_day = days_map[day_name]
        
        long_date = start_date
        while long_date.weekday() != target_day:
            long_date += timedelta(days=1)
        
        hour, minute = map(int, time_str.split(":"))
        long_datetime = long_date.replace(hour=hour, minute=minute)
        schedule.append(long_datetime.isoformat())
        
        return schedule
    
    def create_week_plan(self, week_yaml: str) -> WeekPlan:
        """Create complete week plan from YAML input"""
        
        config = self.parse_week_input(week_yaml)
        
        # Extract configuration
        story = config["STORY"]
        week_start = config["WEEK_START"]
        timezone = config["TIMEZONE"]
        channel_name = config["CHANNEL_NAME"]
        shorts_time = config["SHORTS_TIME"]
        medium_days = config["MEDIUM_DAYS"]
        long_day = config["LONG_DAY"]
        
        # Break story into content pieces
        story_breakdown = self.break_story_into_beats(story)
        
        # Calculate schedule
        schedule = self.calculate_schedule(week_start, shorts_time, medium_days, long_day, timezone)
        logger.info(f"Generated {len(schedule)} scheduled times for {story}")
        
        # Create content pieces
        pieces = []
        schedule_index = 0
        
        # Shorts (7 pieces)
        for i, beat in enumerate(story_breakdown["shorts"]):
            if schedule_index >= len(schedule):
                logger.error(f"Not enough schedule slots for short {i+1}")
                break
            hook, cliffhanger = self.create_hooks_and_cliffhangers(beat, "short")
            piece = ContentPiece(
                type="short",
                title=f"{story} Part {i+1}",
                duration_target=50,  # 50 seconds average
                word_count_target=125,  # 125 words average
                beat_summary=beat,
                hook=hook,
                cliffhanger=cliffhanger,
                scheduled_datetime=schedule[schedule_index],
                filename=f"{story.lower().replace(' ', '_')}_short_{i+1:02d}.mp4"
            )
            pieces.append(piece)
            schedule_index += 1
        
        # Medium videos (2-3 pieces)
        for i, chapter in enumerate(story_breakdown["medium"]):
            if schedule_index >= len(schedule):
                logger.error(f"Not enough schedule slots for medium {i+1}")
                break
            hook, cliffhanger = self.create_hooks_and_cliffhangers(chapter, "medium")
            duration_target = 6 * 60  # 6 minutes average
            piece = ContentPiece(
                type="medium",
                title=f"{story} {chapter}",
                duration_target=duration_target,
                word_count_target=900,  # 900 words average
                beat_summary=chapter,
                hook=hook,
                cliffhanger=cliffhanger,
                scheduled_datetime=schedule[schedule_index],
                filename=f"{story.lower().replace(' ', '_')}_medium_{i+1:02d}.mp4"
            )
            pieces.append(piece)
            schedule_index += 1
        
        # Long video (1 piece)
        if schedule_index < len(schedule):
            long_summary = story_breakdown["long"][0]  # Get first item from list
            hook, cliffhanger = self.create_hooks_and_cliffhangers(long_summary, "long")
            duration_target = 25 * 60  # 25 minutes average
            piece = ContentPiece(
                type="long",
                title=f"{story} Complete Analysis",
                duration_target=duration_target,
                word_count_target=2500,  # 2500 words average
                beat_summary=long_summary,
                hook=hook,
                cliffhanger=cliffhanger,
                scheduled_datetime=schedule[schedule_index],
                filename=f"{story.lower().replace(' ', '_')}_long_complete.mp4"
            )
            pieces.append(piece)
        else:
            logger.error("Not enough schedule slots for long video")
        
        # Create week plan
        week_plan = WeekPlan(
            story=story,
            week_start=week_start,
            timezone=timezone,
            channel_name=channel_name,
            shorts_time=shorts_time,
            medium_days=medium_days,
            long_day=long_day,
            pieces=pieces
        )
        
        return week_plan
    
    def save_week_plan(self, week_plan: WeekPlan) -> Path:
        """Save week plan to JSON file"""
        
        week_id = f"{week_plan.story.lower().replace(' ', '_')}_{week_plan.week_start.replace('-', '')}"
        plan_file = self.plans_dir / f"{week_id}.json"
        
        # Convert to dict for JSON serialization
        plan_data = asdict(week_plan)
        
        with open(plan_file, 'w') as f:
            json.dump(plan_data, f, indent=2)
        
        logger.info(f"Week plan saved to {plan_file}")
        return plan_file
    
    def generate_schedule_summary(self, week_plan: WeekPlan) -> str:
        """Generate week-at-a-glance schedule summary"""
        
        summary = f"""
# 📅 WEEK-AT-A-GLANCE: {week_plan.story}
**Week Starting:** {week_plan.week_start} ({week_plan.timezone})
**Channel:** {week_plan.channel_name}

## 📱 DAILY SHORTS (7x)
"""
        
        shorts = [p for p in week_plan.pieces if p.type == "short"]
        for i, short in enumerate(shorts):
            scheduled_dt = datetime.fromisoformat(short.scheduled_datetime.replace('Z', '+00:00'))
            day_name = scheduled_dt.strftime("%A")
            time_str = scheduled_dt.strftime("%H:%M")
            summary += f"**Day {i+1} ({day_name} {time_str}):** {short.title}\n"
            summary += f"  - Hook: _{short.hook}_\n"
            summary += f"  - Beat: {short.beat_summary}\n"
            summary += f"  - Target: {short.duration_target}s, {short.word_count_target} words\n\n"
        
        summary += "## 🎬 MEDIUM VIDEOS\n"
        mediums = [p for p in week_plan.pieces if p.type == "medium"]
        for medium in mediums:
            scheduled_dt = datetime.fromisoformat(medium.scheduled_datetime.replace('Z', '+00:00'))
            day_time = scheduled_dt.strftime("%A %H:%M")
            summary += f"**{day_time}:** {medium.title}\n"
            summary += f"  - Hook: _{medium.hook}_\n"
            summary += f"  - Chapter: {medium.beat_summary}\n"
            summary += f"  - Target: {medium.duration_target//60}min, {medium.word_count_target} words\n\n"
        
        summary += "## 🎭 LONG VIDEO\n"
        longs = [p for p in week_plan.pieces if p.type == "long"]
        for long in longs:
            scheduled_dt = datetime.fromisoformat(long.scheduled_datetime.replace('Z', '+00:00'))
            day_time = scheduled_dt.strftime("%A %H:%M")
            summary += f"**{day_time}:** {long.title}\n"
            summary += f"  - Hook: _{long.hook}_\n"
            summary += f"  - Analysis: {long.beat_summary}\n"
            summary += f"  - Target: {long.duration_target//60}min, {long.word_count_target} words\n\n"
        
        summary += f"**TOTAL CONTENT:** {len(week_plan.pieces)} videos\n"
        summary += f"**ESTIMATED PRODUCTION TIME:** {sum(p.duration_target for p in week_plan.pieces)//60} minutes of content\n"
        
        return summary

def main():
    """Test the weekly planner"""
    
    # Sample week input
    sample_week = """
WEEK_PLAN:
  STORY: "Final Crisis"
  WEEK_START: "2025-10-26"
  TIMEZONE: "America/Los_Angeles"
  SHORTS_TIME: "09:00"
  MEDIUM_DAYS: ["Tue 12:00", "Thu 12:00"]
  LONG_DAY: "Sun 17:00"
  CHANNEL_NAME: "Epic Motion Comics"
"""
    
    planner = WeeklyPlanner(Path.cwd())
    week_plan = planner.create_week_plan(sample_week)
    plan_file = planner.save_week_plan(week_plan)
    
    print("📅 WEEK PLAN CREATED!")
    print(f"Plan saved to: {plan_file}")
    print("\n" + planner.generate_schedule_summary(week_plan))

if __name__ == "__main__":
    main()