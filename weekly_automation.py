#!/usr/bin/env python3
"""
Weekly Motion Comic Automation
Master script for autonomous weekly content creation and YouTube scheduling

USAGE:
    python weekly_automation.py "Final Crisis"
    python weekly_automation.py --story "Batman Year One" --schedule-only
    python weekly_automation.py --ui  # Start web interface
"""

import json
import asyncio
import argparse
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional
from loguru import logger

class WeeklyAutomation:
    """Master automation system for weekly motion comic content"""
    
    def __init__(self, workspace_root: Path):
        self.workspace_root = workspace_root
        self.scripts_dir = workspace_root / "scripts"
        self.data_dir = workspace_root / "data"
        
        # Ensure directories exist
        (self.data_dir / "plans").mkdir(parents=True, exist_ok=True)
        (self.data_dir / "outputs" / "weekly").mkdir(parents=True, exist_ok=True)
        (self.data_dir / "publish").mkdir(parents=True, exist_ok=True)
    
    def run_script(self, script_name: str, *args) -> subprocess.CompletedProcess:
        """Run a Python script with error handling"""
        
        script_path = self.scripts_dir / script_name
        if not script_path.exists():
            raise FileNotFoundError(f"Script not found: {script_path}")
        
        cmd = ["python", str(script_path)] + list(args)
        logger.info(f"Running: {' '.join(cmd)}")
        
        result = subprocess.run(cmd, capture_output=True, text=True, cwd=self.workspace_root)
        
        if result.returncode != 0:
            logger.error(f"Script failed: {result.stderr}")
            raise RuntimeError(f"Script {script_name} failed: {result.stderr}")
        
        if result.stdout:
            logger.info(f"Output: {result.stdout}")
        
        return result
    
    def generate_week_plan(self, story: str) -> Path:
        """Generate weekly content plan"""
        
        logger.info(f"📅 Generating week plan for: {story}")
        
        # Run weekly planner
        self.run_script("weekly_planner.py", story)
        
        # Find generated plan file
        plans_dir = self.data_dir / "plans"
        plan_files = list(plans_dir.glob("*.json"))
        
        if not plan_files:
            raise FileNotFoundError("No plan file generated")
        
        latest_plan = max(plan_files, key=lambda p: p.stat().st_mtime)
        logger.success(f"Week plan generated: {latest_plan}")
        
        return latest_plan
    
    def generate_scripts(self) -> int:
        """Generate scripts for all content pieces"""
        
        logger.info("✍️ Generating scripts for all content pieces")
        
        # Run script generator
        self.run_script("script_generator.py")
        
        # Count generated scripts
        scripts_dir = self.data_dir / "scripts"
        if scripts_dir.exists():
            script_count = len(list(scripts_dir.glob("*.txt")))
            logger.success(f"Generated {script_count} scripts")
            return script_count
        
        return 0
    
    def create_videos(self) -> int:
        """Create all videos using the assembler"""
        
        logger.info("🎬 Creating videos for all content pieces")
        
        # Run video assembler
        self.run_script("video_assembler.py")
        
        # Count created videos
        videos_dir = self.data_dir / "outputs" / "weekly"
        video_count = len(list(videos_dir.rglob("*.mp4")))
        logger.success(f"Created {video_count} videos")
        
        return video_count
    
    def schedule_uploads(self) -> Dict:
        """Schedule YouTube uploads"""
        
        logger.info("📺 Scheduling YouTube uploads")
        
        # Run YouTube scheduler
        result = self.run_script("youtube_scheduler.py")
        
        # Find CSV report
        csv_dir = self.data_dir / "publish"
        csv_files = list(csv_dir.glob("*.csv"))
        
        if csv_files:
            latest_csv = max(csv_files, key=lambda p: p.stat().st_mtime)
            
            # Parse CSV to get counts
            import csv
            with open(latest_csv) as f:
                reader = csv.DictReader(f)
                uploads = list(reader)
            
            uploaded_count = sum(1 for u in uploads if u.get("status") == "uploaded")
            pending_count = sum(1 for u in uploads if u.get("status") == "pending")
            
            logger.success(f"Upload scheduling complete: {uploaded_count} uploaded, {pending_count} pending")
            
            return {
                "csv_file": latest_csv,
                "total": len(uploads),
                "uploaded": uploaded_count,
                "pending": pending_count
            }
        
        return {"total": 0, "uploaded": 0, "pending": 0}
    
    def run_full_automation(self, story: str) -> Dict:
        """Run complete weekly automation pipeline"""
        
        logger.info(f"🤖 Starting FULL WEEKLY AUTOMATION for: {story}")
        start_time = datetime.now()
        
        try:
            # Step 1: Generate week plan
            plan_file = self.generate_week_plan(story)
            
            # Load plan to get details
            with open(plan_file) as f:
                plan_data = json.load(f)
            
            total_videos = len(plan_data.get("pieces", []))
            
            # Step 2: Generate scripts
            scripts_count = self.generate_scripts()
            
            # Step 3: Create videos
            videos_count = self.create_videos()
            
            # Step 4: Schedule uploads
            upload_results = self.schedule_uploads()
            
            # Calculate completion time
            duration = datetime.now() - start_time
            
            # Generate summary report
            summary = {
                "story": story,
                "status": "COMPLETED",
                "duration": str(duration),
                "plan_file": str(plan_file),
                "total_videos_planned": total_videos,
                "scripts_generated": scripts_count,
                "videos_created": videos_count,
                "uploads_scheduled": upload_results.get("total", 0),
                "uploads_pending": upload_results.get("pending", 0),
                "csv_report": str(upload_results.get("csv_file", "")),
                "completed_at": datetime.now().isoformat()
            }
            
            # Save summary
            summary_file = self.data_dir / "automation_summary.json"
            with open(summary_file, 'w') as f:
                json.dump(summary, f, indent=2)
            
            logger.success(f"🎉 WEEKLY AUTOMATION COMPLETE!")
            logger.success(f"📊 Summary: {summary}")
            
            return summary
            
        except Exception as e:
            logger.error(f"❌ Automation failed: {e}")
            raise
    
    def print_evidence_table(self, csv_file: Path):
        """Print evidence table to console"""
        
        if not csv_file.exists():
            logger.warning("No CSV report found")
            return
        
        import csv
        
        print("\n" + "="*80)
        print("📺 WEEKLY UPLOAD EVIDENCE")
        print("="*80)
        
        with open(csv_file) as f:
            reader = csv.DictReader(f)
            uploads = list(reader)
        
        print(f"{'Type':<8} {'Title':<25} {'Scheduled':<17} {'Status':<10} {'Video ID'}")
        print("-" * 80)
        
        for upload in uploads:
            title = upload.get("title", "")[:24]
            scheduled = upload.get("scheduled_at", "")[:16]
            status = upload.get("status", "").upper()
            video_id = upload.get("video_id", "PENDING")
            
            print(f"{upload.get('type', ''):<8} {title:<25} {scheduled:<17} {status:<10} {video_id}")
        
        print("="*80)

def main():
    """Main CLI interface"""
    
    parser = argparse.ArgumentParser(description="Weekly Motion Comic Automation")
    parser.add_argument("story", nargs="?", help="Story to process (e.g., 'Final Crisis')")
    parser.add_argument("--plan-only", action="store_true", help="Only generate week plan")
    parser.add_argument("--videos-only", action="store_true", help="Only create videos")
    parser.add_argument("--schedule-only", action="store_true", help="Only schedule uploads")
    parser.add_argument("--ui", action="store_true", help="Start web UI")
    parser.add_argument("--evidence", action="store_true", help="Show evidence table")
    
    args = parser.parse_args()
    
    automation = WeeklyAutomation(Path.cwd())
    
    if args.ui:
        # Start web interface
        logger.info("🌐 Starting web interface...")
        try:
            import uvicorn
            uvicorn.run("weekly_api:app", host="0.0.0.0", port=8000, reload=True)
        except ImportError:
            logger.error("FastAPI/uvicorn not installed. Run: pip install fastapi uvicorn")
        return
    
    if args.evidence:
        # Show evidence table
        csv_dir = Path.cwd() / "data" / "publish"
        csv_files = list(csv_dir.glob("*.csv"))
        if csv_files:
            latest_csv = max(csv_files, key=lambda p: p.stat().st_mtime)
            automation.print_evidence_table(latest_csv)
        else:
            logger.warning("No evidence files found")
        return
    
    if not args.story:
        logger.error("Story required. Example: python weekly_automation.py 'Final Crisis'")
        return
    
    try:
        if args.plan_only:
            automation.generate_week_plan(args.story)
        elif args.videos_only:
            automation.create_videos()
        elif args.schedule_only:
            automation.schedule_uploads()
        else:
            # Run full automation
            summary = automation.run_full_automation(args.story)
            
            # Show evidence table
            if summary.get("csv_report"):
                automation.print_evidence_table(Path(summary["csv_report"]))
            
    except Exception as e:
        logger.error(f"Automation failed: {e}")
        return 1
    
    return 0

if __name__ == "__main__":
    # Configure logging
    logger.add("data/automation.log", rotation="1 week", level="INFO")
    
    exit(main())