#!/usr/bin/env python3
"""
Weekly YouTube Scheduler
Integrates with existing YouTube upload system for automated weekly publishing
"""

import json
import asyncio
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any, TYPE_CHECKING
from dataclasses import dataclass, asdict
import csv
from loguru import logger

# Import existing YouTube upload functionality (if available)
import sys
sys.path.append(str(Path(__file__).parent.parent))

YT_AVAILABLE = False
try:
    from scripts.youtube_upload import YouTubeUploader as _YouTubeUploader, VideoMetadata as _VideoMetadata, UploadResult as _YTUploadResult
    YT_AVAILABLE = True
    logger.info("YouTube upload system available")
except ImportError:
    logger.warning("YouTube upload system not available - will save to pending")

if TYPE_CHECKING:
    # For type checkers only; at runtime imports are handled above
    from scripts.youtube_upload import YouTubeUploader as _YouTubeUploader
    from scripts.youtube_upload import VideoMetadata as _VideoMetadata
    from scripts.youtube_upload import UploadResult as _YTUploadResult

@dataclass
class UploadResult:
    """Result of YouTube upload attempt"""
    success: bool
    video_id: Optional[str]
    video_url: Optional[str]
    scheduled_time: Optional[str]
    error_message: Optional[str]

@dataclass
class WeeklyUploadPlan:
    """Complete upload plan for the week"""
    story: str
    week_start: str
    total_videos: int
    uploads: List[Dict]
    csv_file: Path
    status: str  # "planned", "uploading", "completed", "failed"

class WeeklyYouTubeScheduler:
    """Handles automated YouTube uploading and scheduling for weekly content"""
    
    def __init__(self, workspace_root: Path):
        self.workspace_root = workspace_root
        self.pending_dir = workspace_root / "data" / "publish" / "pending"
        self.completed_dir = workspace_root / "data" / "publish" / "completed"
        self.csv_dir = workspace_root / "data" / "publish"
        self.logs_dir = workspace_root / "data" / "publish" / "logs"
        
        # Create directories
        self.pending_dir.mkdir(parents=True, exist_ok=True)
        self.completed_dir.mkdir(parents=True, exist_ok=True)
        self.csv_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        
        # Initialize YouTube uploader if available
        self.youtube_uploader = None
        self._yt_authenticated = False
        if YT_AVAILABLE:
            try:
                self.youtube_uploader = _YouTubeUploader()
                # Try to authenticate; if it fails we'll gracefully fall back to pending
                self._yt_authenticated = self.youtube_uploader.authenticate()
                if self._yt_authenticated:
                    logger.info("YouTube uploader initialized and authenticated")
                else:
                    logger.warning("YouTube uploader initialized but not authenticated; will fall back to pending")
            except Exception as e:
                logger.warning(f"YouTube uploader not available: {e}")
    
    def generate_video_metadata(self, content_piece: dict, video_file: Path) -> Any:
        """Generate optimized metadata for YouTube upload.
        Prefers provided title/description/tags/thumbnail from content_piece; falls back to SEO defaults.
        """

        story = content_piece.get("beat_summary", "Unknown Story")
        content_type = content_piece.get("type", "short")
        provided_title = content_piece.get("title")

        # Base tags we always like to include
        base_tags = [
            "motion comic", "comic analysis", "dc comics", "comics review",
            "comic breakdown", "visual storytelling", "comic critique",
            "sequential art", "comic education", "comic commentary"
        ]
        st_lower = story.lower()
        if "crisis" in st_lower:
            base_tags.extend(["final crisis", "darkseid", "superman", "crisis"])
        if "batman" in st_lower:
            base_tags.extend(["batman", "dark knight"])
        if "superman" in st_lower:
            base_tags.extend(["superman", "man of steel"])

        # Title
        if provided_title:
            seo_title = provided_title
            if content_type == "short" and "#shorts" not in seo_title.lower():
                # Small nudge for shorts discoverability
                seo_title = f"{seo_title} #Shorts"
        else:
            base = content_piece.get("title", "Motion Comic")
            if content_type == "short":
                seo_title = f"{base} - {story[:30]}... #Shorts"
            elif content_type == "medium":
                seo_title = f"{base} - Deep Dive Analysis"
            else:
                seo_title = f"{base} - Complete Breakdown & Review"

        # Ensure title under limit
        if len(seo_title) > 100:
            seo_title = seo_title[:97] + "..."

        # Description: prefer provided
        description = content_piece.get("description")
        if not description:
            hook = content_piece.get("hook", "Epic comic analysis awaits!")
            beat = content_piece.get("beat_summary", "")
            if content_type == "short":
                description = f"""{hook}\n\n{beat[:100]}...\n\nThis is commentary and critique of comic book storytelling techniques. Fair use analysis for educational purposes.\n\n#motioncomic #dccomics #comics #analysis #shorts"""
            else:
                description = f"""{hook}\n\nWelcome to our deep dive into {story}. This analysis covers:\n• Visual storytelling techniques\n• Character development \n• Narrative structure\n• Artistic composition\n\n{beat[:200]}...\n\n⏰ TIMESTAMPS:\n00:00 Introduction\n01:30 Visual Analysis  \n03:00 Character Study\n05:00 Conclusion\n\nThis is commentary and critique for educational purposes under fair use.\n\n🔔 Subscribe for weekly comic analysis!\n\n#motioncomic #dccomics #comics #analysis #review #breakdown"""

        # Tags: merge provided with base
        provided_tags = content_piece.get("tags") or []
        all_tags: List[str] = []
        seen = set()
        for t in (list(provided_tags) + base_tags):
            k = t.lower().strip()
            if k and k not in seen:
                seen.add(k)
                all_tags.append(t)
            if len(all_tags) >= 15:
                break

        scheduled_at = content_piece.get("scheduled_datetime")

        # Choose thumbnail: prefer provided path
        thumb_path = content_piece.get("thumbnail")
        if thumb_path and Path(str(thumb_path)).exists():
            chosen_thumb = Path(str(thumb_path))
        else:
            chosen_thumb = self.create_thumbnail_simple(content_piece, video_file)

        if YT_AVAILABLE:
            metadata = _VideoMetadata(
                title=seo_title,
                description=description,
                tags=all_tags,
                category_id="24",
                privacy_status="private",
                scheduled_publish_time=scheduled_at
            )
            if chosen_thumb and Path(chosen_thumb).exists():
                metadata.thumbnail_path = str(chosen_thumb)
            return metadata
        else:
            return {
                "title": seo_title,
                "description": description,
                "tags": all_tags,
                "category_id": "24",
                "privacy_status": "private",
                "scheduled_publish_time": scheduled_at,
                "thumbnail_path": str(chosen_thumb) if chosen_thumb else None,
            }
    
    def create_thumbnail_simple(self, content_piece: dict, video_file: Path) -> Optional[Path]:
        """Create composite thumbnail from panels; fallback to ffmpeg frame grab"""
        
        thumbnail_dir = self.workspace_root / "data" / "thumbnails"
        thumbnail_dir.mkdir(exist_ok=True)
        
        filename = content_piece.get("filename", "unknown")
        try:
            safe = Path(filename).stem
        except Exception:
            safe = str(filename)
        thumbnail_file = thumbnail_dir / f"{safe}.jpg"
        # Try composite from panels first
        try:
            from scripts.thumbnails import generate_composite_thumbnail
            story = content_piece.get("beat_summary") or content_piece.get("title") or "Story"
            kind = content_piece.get("type", "short")
            title = content_piece.get("title", "Motion Comic")
            out = generate_composite_thumbnail(self.workspace_root, story, kind, title, thumbnail_file)
            if out and out.exists():
                logger.info(f"Thumbnail created (composite): {out}")
                return out
        except Exception as e:
            logger.warning(f"Composite thumbnail failed, falling back: {e}")

        # Fallback: extract frame from middle of video
        # Extract frame from middle of video for thumbnail
        cmd = [
            "ffmpeg", "-y",
            "-i", str(video_file),
            "-ss", "00:00:02",  # 2 seconds in
            "-vframes", "1",
            "-q:v", "2",  # High quality
            str(thumbnail_file)
        ]
        
        try:
            import subprocess
            subprocess.run(cmd, check=True, capture_output=True)
            logger.info(f"Thumbnail created (frame): {thumbnail_file}")
            return thumbnail_file
        except Exception as e:
            logger.warning(f"Failed to create thumbnail: {e}")
            return None
    
    async def upload_single_video(self, content_piece: dict, video_file: Path) -> UploadResult:
        """Upload single video to YouTube"""
        
        if not self.youtube_uploader or not YT_AVAILABLE or not self._yt_authenticated:
            # Save to pending instead
            return self.save_to_pending(content_piece, video_file)
        
        try:
            # Generate metadata
            metadata = self.generate_video_metadata(content_piece, video_file)
            
            # Upload video using existing async API
            yt_result = await self.youtube_uploader.upload_video(
                video_path=str(video_file),
                metadata=metadata
            )
            
            if getattr(yt_result, "success", False) and getattr(yt_result, "video_id", None):
                video_url = f"https://youtube.com/watch?v={yt_result.video_id}"
                
                # Schedule video if time is provided
                scheduled_time = content_piece.get("scheduled_datetime")
                
                logger.info(f"Video uploaded successfully: {yt_result.video_id}")
                return UploadResult(
                    success=True,
                    video_id=yt_result.video_id,
                    video_url=video_url,
                    scheduled_time=scheduled_time,
                    error_message=None
                )
            else:
                return UploadResult(
                    success=False,
                    video_id=None,
                    video_url=None,
                    scheduled_time=None,
                    error_message=getattr(yt_result, "error_message", None) or "Upload failed"
                )
                
        except Exception as e:
            logger.error(f"Upload failed: {e}")
            return UploadResult(
                success=False,
                video_id=None,
                video_url=None,
                scheduled_time=None,
                error_message=str(e)
            )
    
    def save_to_pending(self, content_piece: dict, video_file: Path) -> UploadResult:
        """Save upload info to pending directory when YouTube unavailable"""
        
        filename = content_piece.get("filename", "unknown")
        pending_file = self.pending_dir / f"{filename}.json"
        
        # Generate metadata for when upload becomes available
        metadata = self.generate_video_metadata(content_piece, video_file)
        
        pending_data = {
            "content_piece": content_piece,
            "video_file": str(video_file),
            "metadata": metadata if isinstance(metadata, dict) else {
                "title": "Pending Upload",
                "description": "Upload pending YouTube authentication"
            },
            "created_at": datetime.now().isoformat(),
            "status": "pending_yt_auth"
        }
        
        with open(pending_file, 'w') as f:
            json.dump(pending_data, f, indent=2)
        
        logger.info(f"Upload saved to pending: {pending_file}")
        
        return UploadResult(
            success=False,
            video_id=None,
            video_url=None,
            scheduled_time=content_piece.get("scheduled_datetime"),
            error_message="PENDING YT AUTH"
        )
    
    def _find_video_file(self, piece: dict) -> Optional[Path]:
        """Find the rendered video file across known layouts."""
        # 1) Weekly layout (older pipeline)
        weekly_path = self.workspace_root / "data" / "outputs" / "weekly" / piece.get("type", "short") / piece.get("filename", "unknown")
        if weekly_path.exists():
            return weekly_path
        # 2) New layout: data/outputs/<StoryName>/kind/final.mp4
        story = piece.get("beat_summary") or piece.get("title") or "Unknown Story"
        story_dir = self.workspace_root / "data" / "outputs" / (story.replace(" ", "_") if story else "Unknown") / piece.get("type", "short")
        final_path = story_dir / "final.mp4"
        if final_path.exists():
            return final_path
        # 3) Library index evidence (scan commons)
        outputs = self.workspace_root / "data" / "outputs"
        if outputs.exists():
            candidates = list(outputs.rglob("final.mp4"))
            # Prefer matching kind
            for c in candidates:
                if c.parent.name == piece.get("type", "short"):
                    return c
            if candidates:
                return candidates[0]
        return None

    def schedule_weekly_uploads(self, week_plan_file: Path) -> WeeklyUploadPlan:
        """Process entire week plan and upload all videos"""
        
        # Load week plan
        with open(week_plan_file) as f:
            week_plan = json.load(f)
        
        story = week_plan["story"]
        week_start = week_plan["week_start"]
        pieces = week_plan["pieces"]
        
        logger.info(f"Starting weekly upload for {story} - {len(pieces)} videos")
        
        uploads = []
        
        for piece in pieces:
            content_type = piece["type"]
            filename = piece["filename"]
            
            # Find video file
            video_file = self._find_video_file(piece)
            
            if not video_file or not video_file.exists():
                logger.warning(f"Video file not found: {video_file}")
                upload_result = UploadResult(
                    success=False,
                    video_id=None,
                    video_url=None,
                    scheduled_time=piece.get("scheduled_datetime"),
                    error_message="Video file not found"
                )
            else:
                # Attempt real upload; gracefully falls back to pending when auth unavailable
                upload_result = asyncio.run(self.upload_single_video(piece, video_file))
            
            # Record upload result
            upload_data = {
                "type": piece["type"],
                "title": piece["title"],
                "duration": piece.get("duration_target", 0),
                "scheduled_at": piece.get("scheduled_datetime"),
                "video_id": upload_result.video_id,
                "url": upload_result.video_url,
                "status": "uploaded" if upload_result.success else "pending",
                "error": upload_result.error_message
            }
            
            # Persist per-video JSON in completed/pending folders for observability
            safe_name = Path(filename).stem
            out_json = (self.completed_dir if upload_result.success else self.pending_dir) / f"{safe_name}.json"
            try:
                with open(out_json, 'w') as jf:
                    json.dump(upload_data, jf, indent=2)
            except Exception as e:
                logger.warning(f"Failed to write upload record {out_json}: {e}")

            uploads.append(upload_data)
        
        # Create CSV report
        csv_filename = f"{story.lower().replace(' ', '_')}_{week_start.replace('-', '')}.csv"
        csv_file = self.csv_dir / csv_filename
        
        with open(csv_file, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=[
                "type", "title", "duration", "scheduled_at", "video_id", "url", "status", "error"
            ])
            writer.writeheader()
            writer.writerows(uploads)
        
        # Create upload plan
        upload_plan = WeeklyUploadPlan(
            story=story,
            week_start=week_start,
            total_videos=len(pieces),
            uploads=uploads,
            csv_file=csv_file,
            status="completed" if all(u["status"] == "uploaded" for u in uploads) else "pending"
        )
        logger.info(f"Weekly upload completed: {csv_file}")
        return upload_plan
    
    def generate_evidence_table(self, upload_plan: WeeklyUploadPlan) -> str:
        """Generate evidence table for completed uploads"""
        
        table = f"""
# 📺 WEEKLY UPLOAD EVIDENCE: {upload_plan.story}

**Week Starting:** {upload_plan.week_start}
**Total Videos:** {upload_plan.total_videos}
**Status:** {upload_plan.status.upper()}
**CSV Report:** {upload_plan.csv_file}

## 📊 UPLOAD RESULTS

| Type | Title | Duration | ScheduledAt | videoId | URL | Status |
|------|-------|----------|-------------|---------|-----|--------|"""
        
        for upload in upload_plan.uploads:
            video_id = upload["video_id"] or "PENDING"
            url = upload["url"] or "PENDING YT AUTH"
            status = upload["status"].upper()
            scheduled = upload["scheduled_at"][:16] if upload["scheduled_at"] else "TBD"
            
            table += f"""
| {upload["type"]} | {upload["title"][:20]}... | {upload["duration"]}s | {scheduled} | {video_id} | {url} | {status} |"""
        
        return table

def main():
    """Test YouTube scheduling system"""
    
    scheduler = WeeklyYouTubeScheduler(Path.cwd())
    
    # Check for existing week plan
    plans_dir = Path.cwd() / "data" / "plans"
    plan_files = list(plans_dir.glob("*.json"))
    
    if plan_files:
        latest_plan = max(plan_files, key=lambda p: p.stat().st_mtime)
        logger.info(f"Using plan file: {latest_plan}")
        
        upload_plan = scheduler.schedule_weekly_uploads(latest_plan)
        
        print("📺 YOUTUBE SCHEDULING COMPLETE!")
        print(scheduler.generate_evidence_table(upload_plan))
    else:
        # Fallback: try library index
        lib_idx = Path.cwd() / "data" / "library" / "index.json"
        if lib_idx.exists():
            try:
                data = json.loads(lib_idx.read_text())
                # Emulate a minimal plan from the library index
                pieces = []
                for item in data.get("generated", []):
                    story = item.get("story", "Library")
                    kind = item.get("kind", "short")
                    title = f"{story} — {kind.title()}"
                    filename = f"{story.replace(' ','_').lower()}_{kind}.mp4"
                    pieces.append({
                        "type": kind,
                        "title": title,
                        "filename": filename,
                        "beat_summary": story,
                        "scheduled_datetime": None,
                    })
                fake_plan = {
                    "story": "Library",
                    "week_start": datetime.now().strftime('%Y-%m-%d'),
                    "pieces": pieces,
                }
                tmp = scheduler.logs_dir / "library_auto_plan.json"
                tmp.write_text(json.dumps(fake_plan, indent=2))
                upload_plan = scheduler.schedule_weekly_uploads(tmp)
                print("📺 YOUTUBE SCHEDULING COMPLETE (LIBRARY FALLBACK)!")
                print(scheduler.generate_evidence_table(upload_plan))
            except Exception:
                print("❌ No week plans found. Run weekly_planner.py first.")
        else:
            print("❌ No week plans found. Run weekly_planner.py first.")

if __name__ == "__main__":
    main()