#!/usr/bin/env python3
"""
YouTube Upload System for Motion Comic Studio
Professional-grade automated publishing with OAuth2 authentication,
metadata optimization, and queue management.
"""

import os
import json
import logging
import time
import httplib2
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any
from pathlib import Path
import pickle
import hashlib
import asyncio
from dataclasses import dataclass, asdict
from urllib.parse import urlparse

# Google API imports
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
from google_auth_oauthlib.flow import Flow
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

# PIL for thumbnail generation
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@dataclass
class VideoMetadata:
    """Professional video metadata structure"""
    title: str
    description: str
    tags: List[str]
    category_id: str = "24"  # Entertainment
    privacy_status: str = "public"  # public, private, unlisted
    thumbnail_path: Optional[str] = None
    scheduled_publish_time: Optional[str] = None
    
    # Motion Comic specific metadata
    comic_title: str = ""
    story_duration: int = 0
    act_structure: str = ""
    energy_score: float = 0.0
    retention_optimized: bool = True

@dataclass
class UploadResult:
    """Upload operation result"""
    success: bool
    video_id: Optional[str] = None
    video_url: Optional[str] = None
    error_message: Optional[str] = None
    upload_time: Optional[datetime] = None
    retry_count: int = 0

class YouTubeUploader:
    """
    Professional YouTube upload system with OAuth2, retry logic,
    and metadata optimization for motion comics.
    """
    
    # YouTube API configuration
    API_SERVICE_NAME = 'youtube'
    API_VERSION = 'v3'
    SCOPES = ['https://www.googleapis.com/auth/youtube.upload']
    
    # Upload settings
    VALID_PRIVACY_STATUSES = ('private', 'public', 'unlisted')
    MAX_RETRIES = 3
    RETRIABLE_EXCEPTIONS = (httplib2.HttpLib2Error, IOError)
    RETRIABLE_STATUS_CODES = [500, 502, 503, 504]
    
    def __init__(self, 
                 client_secrets_file: str = "configs/youtube_secrets.json",
                 credentials_file: str = "configs/youtube_credentials.pickle"):
        """
        Initialize YouTube uploader with OAuth2 configuration.
        
        Args:
            client_secrets_file: Path to OAuth2 client secrets JSON
            credentials_file: Path to store/load credentials
        """
        self.client_secrets_file = Path(client_secrets_file)
        self.credentials_file = Path(credentials_file)
        self.service = None
        self.credentials = None
        
        # Ensure config directory exists
        self.client_secrets_file.parent.mkdir(exist_ok=True)
        
        logger.info(f"Initialized YouTube uploader")
        logger.info(f"Client secrets: {self.client_secrets_file}")
        logger.info(f"Credentials: {self.credentials_file}")
    
    def authenticate(self) -> bool:
        """
        Handle OAuth2 authentication flow.
        
        Returns:
            bool: True if authentication successful
        """
        try:
            # Load existing credentials
            if self.credentials_file.exists():
                with open(self.credentials_file, 'rb') as token:
                    self.credentials = pickle.load(token)
            
            # Check if credentials are valid
            if not self.credentials or not self.credentials.valid:
                if self.credentials and self.credentials.expired and self.credentials.refresh_token:
                    # Refresh expired credentials
                    logger.info("Refreshing expired credentials...")
                    self.credentials.refresh(Request())
                else:
                    # Run OAuth2 flow
                    logger.info("Starting OAuth2 authentication flow...")
                    
                    if not self.client_secrets_file.exists():
                        logger.error(f"Client secrets file not found: {self.client_secrets_file}")
                        logger.info("Please download OAuth2 credentials from Google Cloud Console")
                        return False
                    
                    flow = Flow.from_client_secrets_file(
                        str(self.client_secrets_file),
                        scopes=self.SCOPES
                    )
                    flow.redirect_uri = 'urn:ietf:wg:oauth:2.0:oob'
                    
                    auth_url, _ = flow.authorization_url(prompt='consent')
                    
                    print(f"\n🔐 YouTube OAuth2 Authentication Required")
                    print(f"Visit this URL to authorize the application:")
                    print(f"{auth_url}")
                    
                    auth_code = input('\nEnter the authorization code: ').strip()
                    
                    flow.fetch_token(code=auth_code)
                    self.credentials = flow.credentials
                
                # Save credentials for future use
                with open(self.credentials_file, 'wb') as token:
                    pickle.dump(self.credentials, token)
                
                logger.info("✅ Credentials saved successfully")
            
            # Build YouTube service
            self.service = build(
                self.API_SERVICE_NAME, 
                self.API_VERSION, 
                credentials=self.credentials
            )
            
            logger.info("✅ YouTube service authenticated successfully")
            return True
            
        except Exception as e:
            logger.error(f"❌ Authentication failed: {str(e)}")
            return False
    
    def generate_optimized_metadata(self, 
                                   story_data: Dict[str, Any],
                                   video_path: str) -> VideoMetadata:
        """
        Generate SEO-optimized metadata for motion comics.
        
        Args:
            story_data: Story beats and comic information
            video_path: Path to the video file
            
        Returns:
            VideoMetadata: Optimized metadata structure
        """
        # Extract story information
        comic_title = story_data.get('title', 'Motion Comic')
        story_beats = story_data.get('story_beats', {})
        total_duration = story_beats.get('total_duration', 0)
        avg_energy = story_beats.get('avg_energy', 5.0)
        
        # Generate optimized title (under 100 characters)
        title_base = f"{comic_title} - Motion Comic"
        if len(title_base) > 90:
            title_base = f"{comic_title[:80]}... - Motion Comic"
        
        # Add engagement hooks
        hooks = [
            "🎬 EPIC ANIMATED",
            "⚡ SUPER POWERED", 
            "🔥 ACTION PACKED",
            "✨ CINEMATIC"
        ]
        hook = hooks[int(avg_energy * len(hooks) / 10) % len(hooks)]
        title = f"{hook} {title_base}"
        
        # Generate comprehensive description
        description = self._generate_description(story_data, total_duration)
        
        # Generate trending tags
        tags = self._generate_tags(comic_title, story_data)
        
        # Act structure summary
        act_structure = f"Act 1: {story_beats.get('act_1_duration', 0)}s | " \
                       f"Act 2: {story_beats.get('act_2_duration', 0)}s | " \
                       f"Act 3: {story_beats.get('act_3_duration', 0)}s"
        
        return VideoMetadata(
            title=title[:100],  # YouTube title limit
            description=description[:5000],  # YouTube description limit
            tags=tags[:15],  # YouTube tags limit
            comic_title=comic_title,
            story_duration=total_duration,
            act_structure=act_structure,
            energy_score=avg_energy,
            retention_optimized=True
        )
    
    def _generate_description(self, story_data: Dict[str, Any], duration: int) -> str:
        """Generate SEO-optimized video description"""
        comic_title = story_data.get('title', 'Motion Comic')
        story_beats = story_data.get('story_beats', {})
        
        description = f"""🎬 {comic_title} - Professional Motion Comic Animation

Experience this epic story brought to life with:
✨ Cinematic visual effects and Ken Burns camera movement
🎭 Professional AI narration with perfect story timing
🎨 Enhanced colors and dynamic text overlays
🎵 Immersive background music and sound design

📊 STORY STRUCTURE:
• Total Duration: {duration} seconds
• 3-Act Structure optimized for viewer retention
• Energy Level: {story_beats.get('avg_energy', 5)}/10
• Professional story beats and pacing

🎯 CREATED WITH MOTION COMIC STUDIO
Advanced AI-powered comic-to-video transformation featuring:
• Automated story analysis and 3-act structure
• Cinematic visual effects and color enhancement  
• Professional voice synthesis with story timing
• Optimized for maximum viewer engagement

#MotionComic #Animation #Comics #StoryTelling #AIGenerated #Cinematic #Entertainment #VideoContent

🔔 Subscribe for more epic motion comics!
👍 Like if you enjoyed this story!
💬 Comment your favorite moment!

Created: {datetime.now().strftime('%Y-%m-%d')}
Motion Comic Studio v2.0 - Professional Edition
"""
        return description
    
    def _generate_tags(self, comic_title: str, story_data: Dict[str, Any]) -> List[str]:
        """Generate trending tags for YouTube SEO"""
        base_tags = [
            "motion comic",
            "animated comic",
            "comic animation",
            "storytelling",
            "cinematic",
            "AI generated",
            "video comic",
            "entertainment",
            "visual storytelling",
            "animated story"
        ]
        
        # Add comic-specific tags
        title_words = comic_title.lower().split()
        comic_tags = [word for word in title_words if len(word) > 3][:3]
        
        # Add story-specific tags based on energy and content
        story_beats = story_data.get('story_beats', {})
        energy = story_beats.get('avg_energy', 5)
        
        if energy > 7:
            base_tags.extend(["action", "intense", "thrilling"])
        elif energy > 5:
            base_tags.extend(["adventure", "engaging", "dramatic"])
        else:
            base_tags.extend(["story", "narrative", "character"])
        
        return base_tags + comic_tags
    
    def generate_thumbnail(self, 
                          video_path: str, 
                          story_data: Dict[str, Any],
                          output_path: str) -> str:
        """
        Generate professional thumbnail for motion comic video.
        
        Args:
            video_path: Path to the video file
            story_data: Story information
            output_path: Where to save thumbnail
            
        Returns:
            str: Path to generated thumbnail
        """
        try:
            # Create thumbnail dimensions (1280x720 for YouTube)
            width, height = 1280, 720
            thumbnail = Image.new('RGB', (width, height), (20, 25, 35))
            draw = ImageDraw.Draw(thumbnail)
            
            # Add gradient background
            for y in range(height):
                r = int(20 + (45 * y / height))
                g = int(25 + (35 * y / height))
                b = int(35 + (55 * y / height))
                draw.line([(0, y), (width, y)], fill=(r, g, b))
            
            # Load fonts (fallback to default if not available)
            try:
                title_font = ImageFont.truetype("/System/Library/Fonts/Arial.ttf", 72)
                subtitle_font = ImageFont.truetype("/System/Library/Fonts/Arial.ttf", 48)
                meta_font = ImageFont.truetype("/System/Library/Fonts/Arial.ttf", 32)
            except:
                title_font = ImageFont.load_default()
                subtitle_font = ImageFont.load_default()
                meta_font = ImageFont.load_default()
            
            # Get comic title
            comic_title = story_data.get('title', 'MOTION COMIC')
            if len(comic_title) > 20:
                comic_title = comic_title[:17] + "..."
            
            # Add title with outline effect
            title_y = height // 3
            self._draw_text_with_outline(
                draw, comic_title, (width//2, title_y), 
                title_font, (255, 255, 255), (0, 0, 0), 3
            )
            
            # Add "MOTION COMIC" subtitle
            subtitle_y = title_y + 100
            self._draw_text_with_outline(
                draw, "MOTION COMIC", (width//2, subtitle_y),
                subtitle_font, (100, 255, 200), (0, 0, 0), 2
            )
            
            # Add duration and energy info
            story_beats = story_data.get('story_beats', {})
            duration = story_beats.get('total_duration', 0)
            energy = story_beats.get('avg_energy', 5)
            
            meta_y = height - 100
            meta_text = f"⏱️ {duration}s • ⚡ {energy:.1f}/10 Energy • 🎬 AI Generated"
            self._draw_text_with_outline(
                draw, meta_text, (width//2, meta_y),
                meta_font, (200, 200, 200), (0, 0, 0), 1
            )
            
            # Add decorative elements
            self._add_thumbnail_decorations(draw, width, height)
            
            # Save thumbnail
            thumbnail.save(output_path, "JPEG", quality=95)
            logger.info(f"✅ Generated thumbnail: {output_path}")
            
            return output_path
            
        except Exception as e:
            logger.error(f"❌ Thumbnail generation failed: {str(e)}")
            return ""
    
    def _draw_text_with_outline(self, draw, text, position, font, fill_color, outline_color, outline_width):
        """Draw text with outline effect"""
        x, y = position
        
        # Draw outline
        for dx in range(-outline_width, outline_width + 1):
            for dy in range(-outline_width, outline_width + 1):
                if dx != 0 or dy != 0:
                    draw.text((x + dx, y + dy), text, font=font, fill=outline_color, anchor="mm")
        
        # Draw main text
        draw.text((x, y), text, font=font, fill=fill_color, anchor="mm")
    
    def _add_thumbnail_decorations(self, draw, width, height):
        """Add decorative elements to thumbnail"""
        # Add corner accents
        accent_color = (100, 255, 200)
        
        # Top-left accent
        draw.polygon([(0, 0), (80, 0), (0, 80)], fill=accent_color)
        
        # Bottom-right accent
        draw.polygon([(width, height), (width-80, height), (width, height-80)], fill=accent_color)
        
        # Add energy bars
        bar_width = 8
        bar_spacing = 12
        bars_x = 50
        
        for i in range(10):
            bar_height = 20 + (i * 15)
            bar_y = height // 2 - bar_height // 2
            color_intensity = int(255 * (i + 1) / 10)
            bar_color = (color_intensity, 255 - color_intensity, 100)
            
            draw.rectangle([
                bars_x + i * bar_spacing, 
                bar_y, 
                bars_x + i * bar_spacing + bar_width, 
                bar_y + bar_height
            ], fill=bar_color)
    
    async def upload_video(self, 
                          video_path: str,
                          metadata: VideoMetadata,
                          progress_callback: Optional[Any] = None) -> UploadResult:
        """
        Upload video to YouTube with retry logic and progress tracking.
        
        Args:
            video_path: Path to video file
            metadata: Video metadata
            progress_callback: Optional callback for upload progress
            
        Returns:
            UploadResult: Upload operation result
        """
        if not self.service:
            logger.error("❌ YouTube service not authenticated")
            return UploadResult(success=False, error_message="Not authenticated")
        
        if not Path(video_path).exists():
            logger.error(f"❌ Video file not found: {video_path}")
            return UploadResult(success=False, error_message="Video file not found")
        
        logger.info(f"🚀 Starting YouTube upload: {metadata.title}")
        
        # Prepare video metadata for YouTube API
        body = {
            'snippet': {
                'title': metadata.title,
                'description': metadata.description,
                'tags': metadata.tags,
                'categoryId': metadata.category_id
            },
            'status': {
                'privacyStatus': metadata.privacy_status
            }
        }
        
        # Add scheduled publish time if specified
        if metadata.scheduled_publish_time:
            body['status']['publishAt'] = metadata.scheduled_publish_time
        
        # Prepare media upload
        media = MediaFileUpload(
            video_path, 
            chunksize=-1, 
            resumable=True,
            mimetype='video/mp4'
        )
        
        # Upload with retry logic
        for retry in range(self.MAX_RETRIES):
            try:
                logger.info(f"📤 Upload attempt {retry + 1}/{self.MAX_RETRIES}")
                
                # Start upload
                insert_request = self.service.videos().insert(
                    part=','.join(body.keys()),
                    body=body,
                    media_body=media
                )
                
                # Execute upload with progress tracking
                response = await self._execute_upload(insert_request, progress_callback)
                
                if response:
                    video_id = response['id']
                    video_url = f"https://www.youtube.com/watch?v={video_id}"
                    
                    logger.info(f"✅ Upload successful!")
                    logger.info(f"Video ID: {video_id}")
                    logger.info(f"Video URL: {video_url}")
                    
                    # Upload thumbnail if provided
                    if metadata.thumbnail_path and Path(metadata.thumbnail_path).exists():
                        await self._upload_thumbnail(video_id, metadata.thumbnail_path)
                    
                    return UploadResult(
                        success=True,
                        video_id=video_id,
                        video_url=video_url,
                        upload_time=datetime.now(),
                        retry_count=retry
                    )
                
            except HttpError as e:
                if e.resp.status in self.RETRIABLE_STATUS_CODES:
                    logger.warning(f"⚠️ Retriable error: {e}. Retrying...")
                    await asyncio.sleep(2 ** retry)  # Exponential backoff
                    continue
                else:
                    logger.error(f"❌ Non-retriable HTTP error: {e}")
                    return UploadResult(
                        success=False,
                        error_message=str(e),
                        retry_count=retry
                    )
            
            except Exception as e:
                if isinstance(e, self.RETRIABLE_EXCEPTIONS):
                    logger.warning(f"⚠️ Retriable exception: {e}. Retrying...")
                    await asyncio.sleep(2 ** retry)
                    continue
                else:
                    logger.error(f"❌ Non-retriable error: {e}")
                    return UploadResult(
                        success=False,
                        error_message=str(e),
                        retry_count=retry
                    )
        
        logger.error(f"❌ Upload failed after {self.MAX_RETRIES} attempts")
        return UploadResult(
            success=False,
            error_message=f"Failed after {self.MAX_RETRIES} retries",
            retry_count=self.MAX_RETRIES
        )
    
    async def _execute_upload(self, request, progress_callback):
        """Execute upload with progress tracking"""
        response = None
        error = None
        retry = 0
        
        while response is None:
            try:
                logger.info("📤 Uploading...")
                status, response = request.next_chunk()
                
                if status and progress_callback:
                    progress = int(status.progress() * 100)
                    progress_callback(progress)
                    logger.info(f"Upload progress: {progress}%")
                
            except HttpError as e:
                if e.resp.status in self.RETRIABLE_STATUS_CODES:
                    error = f"Retriable HTTP error: {e}"
                    logger.warning(error)
                else:
                    raise e
                
            except Exception as e:
                if isinstance(e, self.RETRIABLE_EXCEPTIONS):
                    error = f"Retriable error: {e}"
                    logger.warning(error)
                else:
                    raise e
            
            if error is not None:
                retry += 1
                if retry > self.MAX_RETRIES:
                    raise Exception(f"Upload failed after {self.MAX_RETRIES} retries")
                
                await asyncio.sleep(2 ** retry)
                error = None
        
        return response
    
    async def _upload_thumbnail(self, video_id: str, thumbnail_path: str):
        """Upload custom thumbnail"""
        try:
            if self.service:
                self.service.thumbnails().set(
                    videoId=video_id,
                    media_body=MediaFileUpload(thumbnail_path, mimetype='image/jpeg')
                ).execute()
                
                logger.info(f"✅ Thumbnail uploaded successfully")
            
        except Exception as e:
            logger.warning(f"⚠️ Thumbnail upload failed: {e}")
    
    def get_video_analytics(self, video_id: str) -> Dict[str, Any]:
        """
        Get basic video analytics (views, likes, comments).
        Note: Full analytics require YouTube Analytics API.
        """
        try:
            if self.service:
                response = self.service.videos().list(
                    part='statistics',
                    id=video_id
                ).execute()
                
                if response['items']:
                    stats = response['items'][0]['statistics']
                    return {
                        'video_id': video_id,
                        'view_count': int(stats.get('viewCount', 0)),
                        'like_count': int(stats.get('likeCount', 0)),
                        'comment_count': int(stats.get('commentCount', 0)),
                        'retrieved_at': datetime.now().isoformat()
                    }
            
        except Exception as e:
            logger.error(f"❌ Failed to get analytics: {e}")
        
        return {}

class UploadQueue:
    """
    Professional upload queue with job management and status tracking.
    """
    
    def __init__(self, queue_file: str = "data/upload_queue.json"):
        self.queue_file = Path(queue_file)
        self.queue_file.parent.mkdir(exist_ok=True)
        self.jobs = []
        self.load_queue()
    
    def add_job(self, video_path: str, story_data: Dict[str, Any], priority: int = 5) -> str:
        """Add upload job to queue"""
        job_id = hashlib.md5(f"{video_path}{time.time()}".encode()).hexdigest()[:12]
        
        job = {
            'id': job_id,
            'video_path': video_path,
            'story_data': story_data,
            'priority': priority,
            'status': 'pending',
            'created_at': datetime.now().isoformat(),
            'attempts': 0,
            'result': None
        }
        
        self.jobs.append(job)
        self.save_queue()
        
        logger.info(f"📋 Added job to upload queue: {job_id}")
        return job_id
    
    def get_next_job(self):
        """Get next pending job by priority"""
        pending_jobs = [job for job in self.jobs if job['status'] == 'pending']
        if pending_jobs:
            return max(pending_jobs, key=lambda x: x['priority'])
        return None
    
    def update_job_status(self, job_id: str, status: str, result: Optional[UploadResult] = None):
        """Update job status"""
        for job in self.jobs:
            if job['id'] == job_id:
                job['status'] = status
                job['updated_at'] = datetime.now().isoformat()
                if result:
                    job['result'] = asdict(result)
                break
        
        self.save_queue()
    
    def load_queue(self):
        """Load queue from file"""
        if self.queue_file.exists():
            try:
                with open(self.queue_file, 'r') as f:
                    self.jobs = json.load(f)
            except Exception as e:
                logger.error(f"Failed to load queue: {e}")
                self.jobs = []
    
    def save_queue(self):
        """Save queue to file"""
        try:
            with open(self.queue_file, 'w') as f:
                json.dump(self.jobs, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save queue: {e}")

async def upload_motion_comic(video_path: str, 
                             story_data: Dict[str, Any],
                             generate_thumbnail: bool = True) -> UploadResult:
    """
    Main function to upload motion comic to YouTube.
    
    Args:
        video_path: Path to the video file
        story_data: Story beats and metadata
        generate_thumbnail: Whether to generate custom thumbnail
        
    Returns:
        UploadResult: Upload operation result
    """
    uploader = YouTubeUploader()
    
    # Authenticate
    if not uploader.authenticate():
        return UploadResult(success=False, error_message="Authentication failed")
    
    # Generate optimized metadata
    metadata = uploader.generate_optimized_metadata(story_data, video_path)
    
    # Generate thumbnail if requested
    if generate_thumbnail:
        thumbnail_path = str(Path(video_path).with_suffix('.jpg'))
        thumbnail_generated = uploader.generate_thumbnail(
            video_path, story_data, thumbnail_path
        )
        if thumbnail_generated:
            metadata.thumbnail_path = thumbnail_path
    
    # Upload video
    def progress_callback(progress):
        print(f"📤 Upload progress: {progress}%")
    
    result = await uploader.upload_video(video_path, metadata, progress_callback)
    
    # Log result
    if result.success:
        logger.info(f"🎉 Motion comic uploaded successfully!")
        logger.info(f"🎬 Video URL: {result.video_url}")
        logger.info(f"📊 Title: {metadata.title}")
        logger.info(f"⏱️ Duration: {metadata.story_duration}s")
        logger.info(f"⚡ Energy Score: {metadata.energy_score}/10")
    else:
        logger.error(f"❌ Upload failed: {result.error_message}")
    
    return result

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Upload motion comic to YouTube")
    parser.add_argument("--video", required=True, help="Path to video file")
    parser.add_argument("--story", required=True, help="Path to story data JSON")
    parser.add_argument("--no-thumbnail", action="store_true", help="Skip thumbnail generation")
    
    args = parser.parse_args()
    
    # Load story data
    with open(args.story, 'r') as f:
        story_data = json.load(f)
    
    # Run upload
    result = asyncio.run(upload_motion_comic(
        args.video, 
        story_data, 
        generate_thumbnail=not args.no_thumbnail
    ))
    
    if result.success:
        print(f"\n🎉 SUCCESS: {result.video_url}")
    else:
        print(f"\n❌ FAILED: {result.error_message}")