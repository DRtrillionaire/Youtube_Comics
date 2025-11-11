#!/usr/bin/env python3
"""
Weekly Video Assembly Pipeline
Handles format detection, fallback assets, and branded intro integration
"""

import json
import os
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
import tempfile
import shutil
from loguru import logger
from PIL import Image, ImageDraw, ImageFont, ImageStat, ImageFilter
from scripts.resource_limiter import limiter, safe_ffmpeg_threads
from math import copysign

@dataclass
class VideoSpec:
    """Video specification for different content types"""
    width: int
    height: int
    fps: int
    format: str  # "vertical" or "horizontal"
    bitrate: str
    audio_bitrate: str

@dataclass
class AssetPack:
    """Collection of assets for video assembly"""
    script_file: Path
    audio_file: Optional[Path]
    panels: List[Path]
    captions_file: Optional[Path]
    background_assets: List[Path]
    intro_file: Optional[Path]

class WeeklyVideoAssembler:
    """Assembles videos for weekly content with fallbacks"""
    
    def __init__(self, workspace_root: Path):
        self.workspace_root = workspace_root
        self.output_dir = workspace_root / "data" / "outputs" / "weekly"
        self.assets_dir = workspace_root / "assets"
        self.temp_dir = workspace_root / "temp"
        
        # Create directories
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        
        # Video specifications
        self.video_specs = {
            "short": VideoSpec(
                width=1080, height=1920, fps=30, format="vertical",
                bitrate="2M", audio_bitrate="128k"
            ),
            "medium": VideoSpec(
                width=1920, height=1080, fps=24, format="horizontal",
                bitrate="4M", audio_bitrate="192k"
            ),
            "long": VideoSpec(
                width=1920, height=1080, fps=24, format="horizontal",
                bitrate="6M", audio_bitrate="192k"
            )
        }
        
        # Create fallback assets
        self._ensure_fallback_assets()
    
    def _ensure_fallback_assets(self):
        """Create fallback assets for when source material is missing"""
        
        fallback_dir = self.assets_dir / "fallbacks"
        fallback_dir.mkdir(parents=True, exist_ok=True)
        
        # Create branded background gradients
        self._create_gradient_backgrounds(fallback_dir)
        
        # Create intro sting
        self._create_intro_sting(fallback_dir)
        
        # Create kinetic text templates
        self._create_text_templates(fallback_dir)
    
    def _create_gradient_backgrounds(self, fallback_dir: Path):
        """Create gradient background images"""
        
        gradients = {
            "dark_blue": "gradient=x0=0:y0=0:x1=1920:y1=1080:stops=0x1a1a2e|1x16213e",
            "dark_red": "gradient=x0=0:y0=0:x1=1920:y1=1080:stops=0x2d1b28|1x3d2b35", 
            "dark_purple": "gradient=x0=0:y0=0:x1=1920:y1=1080:stops=0x1e1e2e|1x2d2d4d"
        }
        
        for name, gradient in gradients.items():
            bg_file = fallback_dir / f"bg_{name}.png"
            if not bg_file.exists():
                cmd = [
                    "ffmpeg", "-y", "-f", "lavfi",
                    "-i", f"color=c=0x1a1a2e:size=1920x1080:duration=1",
                    "-frames:v", "1", str(bg_file)
                ]
                try:
                    subprocess.run(cmd, check=True, capture_output=True)
                    logger.info(f"Created gradient background: {bg_file}")
                except subprocess.CalledProcessError as e:
                    logger.warning(f"Failed to create gradient {name}: {e}")
    
    def _create_intro_sting(self, fallback_dir: Path):
        """Create 1-second branded intro sting"""
        
        intro_file = fallback_dir / "intro_sting.mp4"
        if intro_file.exists():
            return intro_file
        
        # Create simple text-based intro with motion
        cmd = [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "color=c=0x0f0f23:size=1920x1080:duration=1",
            "-vf", (
                "drawtext="
                "fontfile=/System/Library/Fonts/Arial.ttf:"
                "text='MOTION COMIC STUDIO':"
                "fontsize=72:"
                "fontcolor=white:"
                "x=(w-text_w)/2:"
                "y=(h-text_h)/2:"
                "enable='between(t,0.2,0.8)'"
            ),
            "-c:v", "libx264", "-preset", "fast", "-crf", "23",
            str(intro_file)
        ]
        
        try:
            subprocess.run(cmd, check=True, capture_output=True)
            logger.info(f"Created intro sting: {intro_file}")
            return intro_file
        except subprocess.CalledProcessError as e:
            logger.warning(f"Failed to create intro sting: {e}")
            return None
    
    def _create_text_templates(self, fallback_dir: Path):
        """Create kinetic text motion templates"""
        
        # This would create reusable text animation templates
        # For now, we'll handle text overlay in the main assembly
        pass

    def _generate_tts_audio(self, script_file: Path, out_mp3: Path) -> Optional[Path]:
        """Generate TTS narration using macOS 'say' with ffmpeg conversion.
        Falls back gracefully if tools are missing.
        """
        try:
            with open(script_file) as f:
                script = json.load(f)
            # Concatenate segments for narration
            text = " ".join(seg.get("text", "") for seg in script.get("segments", []))
            text = text.strip() or script.get("hook", "")

            out_mp3.parent.mkdir(parents=True, exist_ok=True)
            aiff_path = out_mp3.with_suffix(".aiff")

            # Use macOS 'say' to AIFF
            say_cmd = [
                "say", "-o", str(aiff_path), "--data-format=LEI16@22050",
                text
            ]
            subprocess.run(say_cmd, check=True, capture_output=True)

            # Convert AIFF to MP3 with ffmpeg
            ff_cmd = [
                "ffmpeg", "-y", "-i", str(aiff_path),
                "-ar", "44100", "-ac", "2", "-b:a", "192k",
                str(out_mp3)
            ]
            subprocess.run(ff_cmd, check=True, capture_output=True)

            # Cleanup AIFF
            aiff_path.unlink(missing_ok=True)
            logger.info(f"TTS narration created: {out_mp3}")
            return out_mp3
        except Exception as e:
            logger.warning(f"TTS generation failed, will proceed without narration: {e}")
            return None
    
    def find_or_create_assets(self, content_piece: dict) -> AssetPack:
        """Find existing assets or create fallbacks"""
        
        story = content_piece.get("beat_summary", "Unknown Story")
        content_type = content_piece.get("type", "short")
        
        # Look for script file
        script_file = self.workspace_root / "data" / "scripts" / f"{content_piece['filename']}.json"
        
        # Look for audio file or generate TTS
        audio_file = self.workspace_root / "data" / "audio" / f"{content_piece['filename']}.mp3"
        if not audio_file.exists():
            script_json = self.workspace_root / "data" / "scripts" / f"{Path(content_piece['filename']).with_suffix('').name}.json"
            if script_json.exists():
                gen = self._generate_tts_audio(script_json, audio_file)
                audio_file = gen if gen and gen.exists() else None
            else:
                audio_file = None
        
        # Look for panels
        # Prefer data/panels if available; fallback to assets/fallbacks
        panels_dir = self.workspace_root / "data" / "panels"
        panels = list(panels_dir.glob("*.jpg")) + list(panels_dir.glob("*.png"))
        if not panels:
            panels_dir = self.workspace_root / "assets" / "demo"
            panels = list(panels_dir.glob("*.jpg")) + list(panels_dir.glob("*.png"))
        if not panels:
            # Use fallback backgrounds
            fallback_dir = self.assets_dir / "fallbacks"
            panels = list(fallback_dir.glob("bg_*.png"))
        
        # Captions file
        captions_file = self.workspace_root / "data" / "scripts" / f"{content_piece['filename']}.srt"
        if not captions_file.exists():
            captions_file = None
        
        # Intro file
        intro_file = self.assets_dir / "fallbacks" / "intro_sting.mp4"
        
        return AssetPack(
            script_file=script_file,
            audio_file=audio_file,
            panels=panels[:5],  # Limit to 5 panels max
            captions_file=captions_file,
            background_assets=[],
            intro_file=intro_file if intro_file.exists() else None
        )
    
    def _ensure_story_panels(self, story: str, content_type: str, title: str, beat_text: str, min_panels: int) -> List[Path]:
        panels_root = self.workspace_root / "data" / "panels" / story.replace(" ", "_") / content_type
        panels_root.mkdir(parents=True, exist_ok=True)
        panels = sorted(list(panels_root.glob("panel_*.png")))
        if len(panels) >= min_panels:
            # Prefer using precomputed key moments if available
            try:
                idx = (self.workspace_root / "data" / "moments" / story.replace(" ", "_") / content_type / "index.json")
                if idx.exists():
                    data = json.loads(idx.read_text())
                    moments = data.get("moments", [])
                    if content_type == "short" and moments:
                        # pick top moment close to min_panels
                        best = max(moments, key=lambda m: (min(min_panels, m.get("count", 0)), m.get("avg_score", 0.0)))
                        s, e = int(best.get("start", 0)), int(best.get("end", 0))
                        return panels[s:e][:min_panels]
                    if content_type == "medium" and moments:
                        # concatenate top 2 moments
                        tops = sorted(moments, key=lambda m: m.get("avg_score", 0.0), reverse=True)[:2]
                        sel: List[Path] = []
                        for m in tops:
                            s, e = int(m.get("start", 0)), int(m.get("end", 0))
                            sel.extend(panels[s:e])
                        return sel[:min_panels]
            except Exception:
                pass
            # Fallback: use scene scanner for shorts
            if content_type == "short":
                try:
                    from .scene_scanner import select_for_short  # type: ignore
                except Exception:
                    try:
                        from scripts.scene_scanner import select_for_short  # type: ignore
                    except Exception:
                        select_for_short = None  # type: ignore
                if select_for_short:
                    return select_for_short(panels, min_panels)
            return panels[:min_panels]
        # If not enough panels exist yet, just return whatever is available (may be empty)
        return panels[:min_panels]

    @staticmethod
    def _ahash(img_path: Path) -> int:
        """Compute a simple average-hash (aHash) for perceptual similarity."""
        try:
            im = Image.open(img_path).convert("L").resize((8, 8))
            raw_vals = []
            for y in range(8):
                for x in range(8):
                    val = im.getpixel((x, y))
                    if isinstance(val, tuple):
                        # take first channel
                        raw_vals.append(val[0] if val and isinstance(val[0], (int, float)) else 0)
                    elif isinstance(val, (int, float)):
                        raw_vals.append(val)
                    else:
                        raw_vals.append(0)
            px = [float(v) for v in raw_vals]
            avg = sum(px) / float(len(px))
            bits = 0
            for i, v in enumerate(px):
                bits |= (1 if v >= avg else 0) << i
            return bits
        except Exception:
            return 0

    @staticmethod
    def _hamming(a: int, b: int) -> int:
        return bin(a ^ b).count("1")

    @classmethod
    def dedupe_panels_by_hash(cls, panels: List[Path], distance_threshold: int = 8) -> List[Path]:
        out: List[Path] = []
        hashes: List[int] = []
        for p in panels:
            h = cls._ahash(p)
            if not hashes:
                out.append(p)
                hashes.append(h)
                continue
            if all(cls._hamming(h, prev) > distance_threshold for prev in hashes):
                out.append(p)
                hashes.append(h)
        return out

    def select_panels(self, story: str, kind: str, title: str, beat_text: str, min_panels: int) -> List[Path]:
        """Public helper to choose panels for rendering using the same logic as internal selection."""
        return self._ensure_story_panels(story, kind, title, beat_text, min_panels)
        # Synthesize placeholders
        width, height = (1080, 1920) if content_type == "short" else (1920, 1080)
        font_path = "/System/Library/Fonts/SFNSRounded.ttf"
        try:
            font_title = ImageFont.truetype(font_path, 64)
            font_body = ImageFont.truetype(font_path, 36)
        except Exception:
            font_title = ImageFont.load_default()
            font_body = ImageFont.load_default()
        snippet = (beat_text[:160] + "...") if len(beat_text) > 160 else beat_text
        needed = max(min_panels - len(panels), 0)
        for i in range(1, needed + 1):
            img = Image.new("RGB", (width, height), (26, 26, 46))
            draw = ImageDraw.Draw(img)
            # simple gradient stripes
            for y in range(0, height, 8):
                c = 26 + (y * 10 // height)
                draw.line([(0, y), (width, y)], fill=(c, 26, 46))
            # title
            draw.text((50, 50), title[:40], font=font_title, fill=(240, 240, 240))
            # snippet wrapped
            body_y = 150
            line = ""
            for word in snippet.split():
                trial = (line + " " + word).strip()
                if draw.textlength(trial, font=font_body) < width - 100:
                    line = trial
                else:
                    draw.text((50, body_y), line, font=font_body, fill=(220, 220, 220))
                    body_y += 50
                    line = word
            if line:
                draw.text((50, body_y), line, font=font_body, fill=(220, 220, 220))
            out = panels_root / f"panel_{len(panels)+i:02d}.png"
            img.save(out)
            panels.append(out)
        return panels[:min_panels]

    def _analyze_panels_for_mood(self, panels: List[Path]) -> tuple[str, float, float]:
        """Inspect up to first 3 panels and return (mood, avg_brightness, avg_saturation).
        brightness, saturation in 0..1 range using HSV means on 64x64.
        """
        if not panels:
            return ("calm", 0.5, 0.4)
        bs, ss, n = 0.0, 0.0, 0
        for p in panels[:3]:
            try:
                im = Image.open(p).convert("RGB").resize((64,64))
                hsv = im.convert("HSV")
                st = ImageStat.Stat(hsv)
                s_mean = float(st.mean[1]) / 255.0
                v_mean = float(st.mean[2]) / 255.0
                ss += s_mean
                bs += v_mean
                n += 1
            except Exception:
                continue
        if n == 0:
            return ("calm", 0.5, 0.4)
        avg_b = bs / n
        avg_s = ss / n
        # Simple mapping to moods
        if avg_b < 0.35:
            mood = "tense"
        elif avg_s < 0.28:
            mood = "mystery"
        elif avg_b > 0.7 and avg_s > 0.45:
            mood = "heroic"
        else:
            mood = "calm"
        return (mood, avg_b, avg_s)

    def _select_music_for_panels(self, panels: List[Path]) -> tuple[Path | None, float, str]:
        """Return (music_path, bg_volume, mood). If not found, (None, default_vol, 'none')."""
        mood, b, s = self._analyze_panels_for_mood(panels)
        music_dir = self.assets_dir / "music"
        def _first_existing(name: str) -> Optional[Path]:
            for ext in (".m4a", ".mp3", ".aac"):
                p = music_dir / f"{name}{ext}"
                if p.exists():
                    return p
            return None
        candidates = {
            "heroic": _first_existing("heroic"),
            "tense": _first_existing("tense"),
            "mystery": _first_existing("mystery"),
            "calm": _first_existing("calm"),
        }
        bg_vol = {
            "heroic": 0.28,
            "tense": 0.22,
            "mystery": 0.24,
            "calm": 0.20,
        }.get(mood, 0.25)
        path = candidates.get(mood)
        if path and path.exists():
            return path, bg_vol, mood
        # Fallback to generic bg if present, else None
        generic = _first_existing("bg") or (music_dir / "bg.mp3")
        if generic.exists():
            return generic, 0.25, "generic"
        return None, 0.0, "none"

    def _salient_pan_direction(self, panel: Path) -> str:
        """Heuristic pan direction toward salient region using edge-weighted centroid.
        Returns one of: 'h_lr' (left->right), 'h_rl', 'v_tb', 'v_bt'. Falls back to 'h_lr'.
        """
        try:
            im = Image.open(panel).convert("RGB").resize((256, 256))
            edges = im.convert("L").filter(ImageFilter.FIND_EDGES)
            pix = edges.load()
            if pix is None:
                return "h_lr"
            w, h = edges.size
            sx = sy = sw = 0.0
            # stride 2 for speed
            for y in range(0, h, 2):
                for x in range(0, w, 2):
                    pv = pix[x, y]
                    if isinstance(pv, tuple):
                        v = float(sum(pv)) / max(1, len(pv))
                    else:
                        v = float(pv)
                    if v <= 0:
                        continue
                    sx += x * v
                    sy += y * v
                    sw += v
            if sw <= 0:
                return "h_lr"
            cx = sx / sw
            cy = sy / sw
            # compare to center
            dx = (cx - (w / 2)) / (w / 2)
            dy = (cy - (h / 2)) / (h / 2)
            if abs(dx) >= abs(dy):
                # horizontal pan toward target
                return "h_lr" if dx > 0 else "h_rl"
            else:
                return "v_tb" if dy > 0 else "v_bt"
        except Exception:
            return "h_lr"

    def create_kinetic_text_video(self, script_data: dict, video_spec: VideoSpec, 
                                output_file: Path) -> bool:
        """Create kinetic text video when panels aren't available"""
        
        segments = script_data.get("segments", [])
        if not segments:
            return False
        
        # Create background
        bg_color = "0x1a1a2e"  # Dark blue
        temp_bg = self.temp_dir / "temp_bg.mp4"
        
        total_duration = script_data.get("total_duration", 60)
        
        # Create base background video
        cmd_bg = [
            "ffmpeg", "-y",
            "-f", "lavfi", 
            "-i", f"color=c={bg_color}:size={video_spec.width}x{video_spec.height}:duration={total_duration}",
            "-c:v", "libx264", "-preset", "fast",
            str(temp_bg)
        ]
        
        try:
            subprocess.run(cmd_bg, check=True, capture_output=True)
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to create background: {e}")
            return False
        
        # Create text overlays for each segment
        filter_complex = []
        
        for i, segment in enumerate(segments):
            text = segment['text'].replace("'", "\\'").replace('"', '\\"')
            start_time = segment['start_time']
            end_time = segment['end_time']
            
            # Text size based on content type
            if video_spec.format == "vertical":
                fontsize = 48 if len(text) > 100 else 56
                x_pos = "(w-text_w)/2"
                y_pos = f"{200 + i * 100}"
            else:
                fontsize = 36 if len(text) > 100 else 42
                x_pos = "(w-text_w)/2"
                y_pos = f"{150 + i * 80}"
            
            text_filter = (
                f"drawtext="
                f"text='{text[:100]}...' if len(text) > 100 else text:"
                f"fontsize={fontsize}:"
                f"fontcolor=white:"
                f"x={x_pos}:"
                f"y={y_pos}:"
                f"enable='between(t,{start_time},{end_time})'"
            )
            
            filter_complex.append(text_filter)
        
        # Combine all text overlays
        vf_filter = ",".join(filter_complex)
        
        cmd_final = [
            "ffmpeg", "-y",
            "-i", str(temp_bg),
            "-vf", vf_filter,
            "-c:v", "libx264", "-preset", "fast", "-crf", "23",
            "-pix_fmt", "yuv420p",
            str(output_file)
        ]
        
        try:
            subprocess.run(cmd_final, check=True, capture_output=True)
            logger.info(f"Created kinetic text video: {output_file}")
            
            # Cleanup
            temp_bg.unlink(missing_ok=True)
            return True
            
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to create kinetic text video: {e}")
            return False
    
    def assemble_panel_video(self, assets: AssetPack, content_piece: dict, 
                           output_file: Path) -> bool:
        """Assemble video from comic panels with Ken Burns effects"""
        
        content_type = content_piece.get("type", "short")
        video_spec = self.video_specs[content_type]
        
        if not assets.panels:
            logger.warning("No panels available, falling back to kinetic text")
            # Load script data
            if assets.script_file.exists():
                with open(assets.script_file) as f:
                    script_data = json.load(f)
                return self.create_kinetic_text_video(script_data, video_spec, output_file)
            return False
        
        # Calculate timing per panel
        total_duration = content_piece.get("duration_target", 60)
        panel_duration = total_duration / len(assets.panels)
        
        # Create input list for ffmpeg
        temp_concat = self.temp_dir / "concat_list.txt"
        temp_videos = []
        
        try:
            for i, panel in enumerate(assets.panels):
                temp_video = self.temp_dir / f"panel_{i}.mp4"
                temp_videos.append(temp_video)
                
                # Ken Burns effect parameters
                zoom_start = 1.0
                zoom_end = 1.2 if i % 2 == 0 else 1.1
                
                # Create individual panel video with Ken Burns
                cmd_panel = [
                    "ffmpeg", "-y",
                    "-i", str(panel),
                    "-vf", (
                        f"scale={video_spec.width}:{video_spec.height}:force_original_aspect_ratio=decrease,"
                        f"pad={video_spec.width}:{video_spec.height}:(ow-iw)/2:(oh-ih)/2:black,"
                        f"zoompan=z='min(zoom+0.001,{zoom_end})':d={int(panel_duration * video_spec.fps)}:"
                        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={video_spec.width}x{video_spec.height}"
                    ),
                    "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                    "-t", str(panel_duration),
                    str(temp_video)
                ]
                
                subprocess.run(cmd_panel, check=True, capture_output=True)
            
            # Create concat file
            with open(temp_concat, 'w') as f:
                for temp_video in temp_videos:
                    f.write(f"file '{temp_video}'\\n")
            
            # Concatenate all panel videos
            cmd_concat = [
                "ffmpeg", "-y",
                "-f", "concat", "-safe", "0", "-i", str(temp_concat),
                "-c", "copy",
                str(output_file)
            ]
            
            subprocess.run(cmd_concat, check=True, capture_output=True)
            logger.info(f"Assembled panel video: {output_file}")
            
            return True
            
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to assemble panel video: {e}")
            return False
        finally:
            # Cleanup temp files
            for temp_video in temp_videos:
                temp_video.unlink(missing_ok=True)
            temp_concat.unlink(missing_ok=True)
    
    def add_audio_and_intro(self, video_file: Path, assets: AssetPack, 
                          content_piece: dict, final_output: Path) -> bool:
        """Add audio, intro, and final polish to video"""
        
        content_type = content_piece.get("type", "short")
        video_spec = self.video_specs[content_type]
        
        inputs = ["-i", str(video_file)]
        filter_parts = []
        
        # Add intro if available
        intro_offset = 0
        if assets.intro_file and content_type != "short":  # No intro for shorts
            inputs.extend(["-i", str(assets.intro_file)])
            intro_offset = 1.0
            filter_parts.append("[1:v][0:v]concat=n=2:v=1:a=0[video]")
        else:
            filter_parts.append("[0:v]copy[video]")
        
        # Add audio if available
        audio_input = None
        if assets.audio_file and assets.audio_file.exists():
            inputs.extend(["-i", str(assets.audio_file)])
            audio_input = f"[{len(inputs)//2-1}:a]"
            
            # Audio processing with loudness normalization
            filter_parts.append(
                f"{audio_input}loudnorm=I=-16:TP=-1.5:LRA=11[audio]"
            )
        
        # Build ffmpeg command
        cmd = ["ffmpeg", "-y"] + inputs
        
        if filter_parts:
            cmd.extend(["-filter_complex", ";".join(filter_parts)])
            cmd.extend(["-map", "[video]"])
            if audio_input:
                cmd.extend(["-map", "[audio]"])
        
        # Video encoding settings
        cmd.extend([
            "-c:v", "libx264", "-preset", "fast", "-crf", "23",
            "-b:v", video_spec.bitrate,
            "-pix_fmt", "yuv420p"
        ])
        
        # Audio encoding settings
        if audio_input:
            cmd.extend([
                "-c:a", "aac", "-b:a", video_spec.audio_bitrate
            ])
        
        cmd.append(str(final_output))
        
        try:
            subprocess.run(cmd, check=True, capture_output=True)
            logger.info(f"Final video created: {final_output}")
            return True
            
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to create final video: {e}")
            return False
    
    def create_simple_video(self, content_piece: dict, output_file: Path) -> bool:
        """Create simple video using existing successful approach"""
        
        content_type = content_piece.get("type", "short")
        video_spec = self.video_specs[content_type]
        duration = content_piece.get("duration_target", 60)
        
        # Use existing successful video as base
        demo_video = self.workspace_root / "assets" / "demo" / "final_test.mp4"
        if demo_video.exists():
            # Copy and resize existing video
            cmd = [
                "ffmpeg", "-y",
                "-i", str(demo_video),
                "-vf", f"scale={video_spec.width}:{video_spec.height}:force_original_aspect_ratio=decrease,pad={video_spec.width}:{video_spec.height}:(ow-iw)/2:(oh-ih)/2:black",
                "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                "-t", str(duration),
                "-an",  # Remove audio for now
                str(output_file)
            ]
        else:
            # Create simple gradient video
            fallback_bg = self.assets_dir / "fallbacks" / "bg_dark_blue.png"
            cmd = [
                "ffmpeg", "-y",
                "-loop", "1", "-i", str(fallback_bg),
                "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                "-t", str(duration),
                "-pix_fmt", "yuv420p",
                str(output_file)
            ]
        
        try:
            subprocess.run(cmd, check=True, capture_output=True)
            logger.info(f"Created simple video: {output_file}")
            return True
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to create simple video: {e}")
            return False
    
    def _estimate_readability_seconds(self, panel: Path) -> float:
        """Estimate reading time based on bright pixel ratio (speech balloons proxy).
        Returns a duration in seconds (clamped).
        """
        try:
            im = Image.open(panel).convert("L").resize((256, 256))
            # Count bright pixels (white balloons/text regions)
            pix = im.load()
            if pix is None:
                return 2.5
            w, h = im.size
            bright = 0
            total = w * h
            for y in range(0, h, 2):
                for x in range(0, w, 2):
                    pv = pix[x, y]
                    if isinstance(pv, tuple):
                        v = float(sum(pv)) / max(1, len(pv))
                    else:
                        v = float(pv)
                    if v >= 230.0:
                        bright += 1
            frac = bright / max(1, (total // 4))  # adjusted for stride
            # Map bright fraction to time: base + scale
            dur = 2.2 + 4.0 * min(1.0, frac)
            return float(max(2.0, min(7.0, dur)))
        except Exception:
            return 2.5

    def _compute_readability_durations(self, panels: List[Path], total_target: float) -> List[float]:
        raw = [self._estimate_readability_seconds(p) for p in panels]
        s = sum(raw) or 1.0
        # Normalize to target while preserving min readability (>= 1.8s/panel)
        scaled = [max(1.8, (r / s) * total_target) for r in raw]
        # Re-adjust small drift
        k = (total_target / max(1e-6, sum(scaled)))
        return [v * k for v in scaled]

    def _detect_subpanels(self, panel: Path) -> List[tuple[int,int,int,int]]:
        """Heuristic detection of subpanels inside a page image using bright gutters.
        Returns a list of boxes (x,y,w,h). Falls back to single full image.
        """
        boxes: List[tuple[int,int,int,int]] = []
        try:
            im = Image.open(panel).convert("L")
            w, h = im.size
            # Work on downscaled image for speed
            ds_w = 512
            scale = ds_w / float(w)
            ds_h = max(1, int(h * scale))
            sim = im.resize((ds_w, ds_h))
            pix = sim.load()
            if pix is None:
                raise RuntimeError("no pix")
            # Column bright ratios
            col_bright = []
            for x in range(ds_w):
                b = 0
                for y in range(0, ds_h, 2):
                    pv = pix[x, y]
                    v = float(sum(pv))/len(pv) if isinstance(pv, tuple) else float(pv)
                    if v >= 245:
                        b += 1
                col_bright.append(b / (ds_h / 2))
            row_bright = []
            for y in range(ds_h):
                b = 0
                for x in range(0, ds_w, 2):
                    pv = pix[x, y]
                    v = float(sum(pv))/len(pv) if isinstance(pv, tuple) else float(pv)
                    if v >= 245:
                        b += 1
                row_bright.append(b / (ds_w / 2))
            # Find prominent gutters (peaks) above thresholds
            def find_gutters(arr, min_gap, thr):
                idxs = []
                last = -9999
                for i, v in enumerate(arr):
                    if v >= thr and (i - last) >= min_gap:
                        # local max window
                        window = arr[max(0, i-2):min(len(arr), i+3)]
                        if arr[i] == max(window):
                            idxs.append(i)
                            last = i
                return idxs
            v_gutters = find_gutters(col_bright, max(20, ds_w//10), 0.65)
            h_gutters = find_gutters(row_bright, max(20, ds_h//10), 0.65)
            # Build splits (include edges)
            xs = [0] + v_gutters + [ds_w]
            ys = [0] + h_gutters + [ds_h]
            # Create boxes from grid cells
            for i in range(len(xs)-1):
                for j in range(len(ys)-1):
                    x0, x1 = xs[i], xs[i+1]
                    y0, y1 = ys[j], ys[j+1]
                    cw = x1 - x0
                    ch = y1 - y0
                    if cw < ds_w * 0.2 or ch < ds_h * 0.2:
                        continue
                    # Map back to original size
                    ox = int(x0 / scale)
                    oy = int(y0 / scale)
                    ow = int(cw / scale)
                    oh = int(ch / scale)
                    boxes.append((ox, oy, ow, oh))
            # Limit to top 3 largest boxes, then sort into reading order (top-to-bottom, then left-to-right)
            boxes = sorted(boxes, key=lambda b: b[2]*b[3], reverse=True)[:3]
            boxes = sorted(boxes, key=lambda b: (b[1], b[0]))
        except Exception:
            boxes = []
        if not boxes:
            # Fallback to single full-frame panel
            try:
                im = Image.open(panel)
                w, h = im.size
                return [(0, 0, w, h)]
            except Exception:
                return [(0, 0, 100, 100)]
        return boxes

    def render_from_panels(self, panels: List[Path], spec: VideoSpec, duration: float, captions_file: Optional[Path], audio_file: Optional[Path], final_output: Path, panel_durations: Optional[List[float]] = None, readability: bool = False) -> Tuple[bool, str]:
        """Render a video from images with Ken Burns and optional burned captions.
        Returns (ok, ffmpeg_log)
        """
        # Fit timing to narration when available for perfect pacing
        total = float(duration)
        if audio_file and Path(audio_file).exists():
            # Only extend total upward if narration is longer; never shrink to avoid abrupt cuts
            try:
                r = subprocess.run([
                    "ffprobe","-v","error","-show_entries","format=duration",
                    "-of","default=noprint_wrappers=1:nokey=1", str(audio_file)
                ], capture_output=True, text=True, check=True)
                asec = float((r.stdout or "0").strip() or 0)
                if asec > 0.0 and asec + 0.6 > total:
                    total = asec + 0.6
            except Exception:
                pass
        # Per-panel durations: explicit list, readability mode, or equal split
        if panel_durations and len(panel_durations) == len(panels):
            durations = [max(0.8, float(d)) for d in panel_durations]
            total = sum(durations)
        elif readability or os.environ.get("YTC_READABLE", "0") == "1":
            durations = self._compute_readability_durations(panels, total)
        else:
            per = max(0.8, total / max(1, len(panels)))
            durations = [per] * len(panels)
        # Pace bias multiplier (e.g., 1.1 = slower, longer durations)
        try:
            pace = float(os.environ.get("YTC_PACE", "1.0"))
        except Exception:
            pace = 1.0
        if abs(pace - 1.0) > 1e-3:
            durations = [max(0.8, d * pace) for d in durations]
            # Re-normalize to total target unless audio dictates otherwise
            k = total / max(1e-6, sum(durations))
            durations = [d * k for d in durations]
        temp_vids = []
        temp_durs: List[float] = []
        log_tail = ""
        try:
            # Decide cinematic style and mood-aware parameters
            mood, b_avg, s_avg = self._analyze_panels_for_mood(panels)
            style = os.environ.get("YTC_STYLE", "dramatic").lower()
            # Zoom and EQ tuning
            zoom_base = 1.10 if style == "dramatic" else 1.06
            zoom_boost = {
                "heroic": 0.05,
                "tense": 0.02,
                "mystery": 0.01,
                "calm": 0.00,
            }.get(mood, 0.02)
            zoom_max = zoom_base + zoom_boost
            # EQ tuning by mood/style
            c_base = 1.08 if style == "dramatic" else 1.03
            s_base = 1.18 if style == "dramatic" else 1.08
            br_base = 0.02 if style == "dramatic" else 0.01
            if mood == "tense":
                c_base += 0.04; s_base -= 0.06; br_base -= 0.01
            elif mood == "heroic":
                s_base += 0.06; br_base += 0.01
            elif mood == "mystery":
                s_base -= 0.08; c_base += 0.02; br_base -= 0.01
            # Vignette strength
            vig = 0.28 if style == "dramatic" else 0.16
            # per-panel small video with scale/pad + eq + unsharp
            for idx, panel in enumerate(panels):
                tmp = self.temp_dir / f"p_{idx:02d}.mp4"
                vf_chain = []
                # Scale/pad base
                vf_chain.append(
                    f"scale={spec.width}:{spec.height}:force_original_aspect_ratio=decrease,"
                    f"pad={spec.width}:{spec.height}:(ow-iw)/2:(oh-ih)/2:black"
                )
                # Ken Burns with gentle pan across the page for better flow (vertical shorts emphasized)
                fast_mode = os.environ.get("YTC_FAST") == "1"
                d_this = float(durations[idx])
                direction = None
                if not fast_mode:
                    frames = int(d_this * spec.fps)
                    pan_mode = os.environ.get("YTC_PAN", "smart").lower()
                    if pan_mode == "smart":
                        direction = self._salient_pan_direction(panel)
                    # Build expressions based on chosen direction (fallbacks included)
                    if direction in ("h_lr", None):
                        vf_chain.append(
                            f"zoompan=z='min(zoom+0.001,{zoom_max:.2f})':d={frames}:x='(iw - iw/zoom)*(on/{frames})':y='ih/2-(ih/zoom/2)':s={spec.width}x{spec.height}"
                        )
                    elif direction == "h_rl":
                        vf_chain.append(
                            f"zoompan=z='min(zoom+0.001,{zoom_max:.2f})':d={frames}:x='(iw - iw/zoom)*(1 - on/{frames})':y='ih/2-(ih/zoom/2)':s={spec.width}x{spec.height}"
                        )
                    elif direction == "v_tb":
                        vf_chain.append(
                            f"zoompan=z='min(zoom+0.001,{zoom_max:.2f})':d={frames}:x='iw/2-(iw/zoom/2)':y='(ih - ih/zoom)*(on/{frames})':s={spec.width}x{spec.height}"
                        )
                    else:  # v_bt
                        vf_chain.append(
                            f"zoompan=z='min(zoom+0.001,{zoom_max:.2f})':d={frames}:x='iw/2-(iw/zoom/2)':y='(ih - ih/zoom)*(1 - on/{frames})':s={spec.width}x{spec.height}"
                        )
                # Subtle enhancement and sharpening
                vf_chain.append(f"eq=contrast={c_base:.2f}:brightness={br_base:.2f}:saturation={s_base:.2f},unsharp=5:5:1.0")
                # Optional debug overlay for review builds
                if os.environ.get("YTC_DEBUG_OVERLAY", "0") == "1":
                    try:
                        fontfile = "/System/Library/Fonts/Arial.ttf"
                        overlay_txt = f"P{idx+1}/{len(panels)}  {d_this:.1f}s  {direction or 'h_lr'}  {mood}"
                        vf_chain.append(
                            "drawtext="
                            f"fontfile={fontfile}:"
                            f"text='{overlay_txt}':"
                            "fontcolor=white:fontsize=24:x=20:y=h-40:box=1:boxcolor=0x00000088"
                        )
                    except Exception:
                        pass
                # Soft vignette for cinematic focus
                vf_chain.append(f"vignette={vig:.2f}")
                # Per-panel fades for smoother joins
                fade_in = 0.35 if style == "dramatic" else 0.25
                fade_out = fade_in
                fade_out_start = max(0.0, d_this - fade_out)
                vf_chain.append(f"fade=t=in:st=0:d={fade_in}")
                vf_chain.append(f"fade=t=out:st={fade_out_start:.3f}:d={fade_out}")
                preset = "fast" if not fast_mode else "faster"
                use_hw = os.environ.get("YTC_HWACCEL") == "1"
                vcodec = "h264_videotoolbox" if use_hw else "libx264"
                # Optional intra-page panelization
                panelize = os.environ.get("YTC_PANELIZE", "1") == "1"
                sub_boxes = self._detect_subpanels(panel) if panelize else [(0, 0, 0, 0)]
                # Allocate sub-durations evenly (min 1.0s)
                nsubs = max(1, len(sub_boxes))
                sub_d = max(1.0, d_this / nsubs)
                # Generate one or more segments for this page
                for sidx, box in enumerate(sub_boxes):
                    stmp = self.temp_dir / f"p_{idx:02d}_{sidx:02d}.mp4"
                    temp_vids.append(stmp)
                    temp_durs.append(sub_d)
                    svf = []
                    if len(sub_boxes) > 1:
                        x, y, w0, h0 = box
                        if w0 > 0 and h0 > 0:
                            svf.append(f"crop={w0}:{h0}:{x}:{y}")
                    # apply base scale/pad after crop (or directly if no crop)
                    svf.append(
                        f"scale={spec.width}:{spec.height}:force_original_aspect_ratio=decrease,"
                        f"pad={spec.width}:{spec.height}:(ow-iw)/2:(oh-ih)/2:black"
                    )
                    # Gentle zoom
                    frames = int(sub_d * spec.fps)
                    svf.append(f"zoompan=z='min(zoom+0.001,{zoom_max:.2f})':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={spec.width}x{spec.height}")
                    # Enhancements and fades
                    svf.append(f"eq=contrast={c_base:.2f}:brightness={br_base:.2f}:saturation={s_base:.2f},unsharp=5:5:1.0")
                    if os.environ.get("YTC_DEBUG_OVERLAY", "0") == "1":
                        try:
                            fontfile = "/System/Library/Fonts/Arial.ttf"
                            overlay_txt = f"Pg{idx+1} Pnl{sidx+1}/{nsubs} {sub_d:.1f}s {mood}"
                            svf.append(
                                "drawtext="
                                f"fontfile={fontfile}:"
                                f"text='{overlay_txt}':"
                                "fontcolor=white:fontsize=22:x=20:y=h-40:box=1:boxcolor=0x00000088"
                            )
                        except Exception:
                            pass
                    svf.append(f"vignette={vig:.2f}")
                    fade_in = 0.35 if style == "dramatic" else 0.25
                    fade_out = fade_in
                    fade_out_start = max(0.0, sub_d - fade_out)
                    svf.append(f"fade=t=in:st=0:d={fade_in}")
                    svf.append(f"fade=t=out:st={fade_out_start:.3f}:d={fade_out}")
                    cmd = [
                        "ffmpeg", "-y", "-loop", "1", "-t", f"{sub_d:.3f}", "-i", str(panel),
                        "-vf", ",".join(svf), "-r", str(spec.fps),
                        "-c:v", vcodec, "-preset", preset,
                    ]
                    if use_hw:
                        cmd += ["-b:v", spec.bitrate]
                    else:
                        cmd += ["-crf", "22"]
                    cmd += ["-threads", safe_ffmpeg_threads(), str(stmp)]
                    with limiter.ffmpeg():
                        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
                    log_tail = "\n".join(res.stderr.splitlines()[-20:])
            # Merge segments: optional crossfade or concat copy
            base = self.temp_dir / "base_panels.mp4"
            use_xfade = (os.environ.get("YTC_XFADE", "0") == "1") and len(temp_vids) >= 2
            xf_d = 0.3
            try:
                xf_d = float(os.environ.get("YTC_XFADE_DUR", str(xf_d)))
            except Exception:
                xf_d = 0.3
            if use_xfade:
                # Build a filter_complex that chains xfade transitions between all segments
                cmd = ["ffmpeg", "-y"]
                for t in temp_vids:
                    cmd += ["-i", str(t)]
                # Chain: [0:v][1:v]xfade=... [v01]; [v01][2:v]xfade=... [v02]; ...
                fc_parts = []
                prev = "[0:v]"
                cum = float(temp_durs[0])
                for i in range(1, len(temp_vids)):
                    cur = f"[{i}:v]"
                    out = f"[v{i:02d}]"
                    offset = max(0.0, cum - xf_d)
                    fc_parts.append(f"{prev}{cur}xfade=transition=fade:duration={xf_d:.3f}:offset={offset:.3f}{out}")
                    prev = out
                    # xfade reduces combined by xf_d
                    cum = cum + float(temp_durs[i]) - xf_d
                cmd += ["-filter_complex", ";".join(fc_parts)]
                cmd += ["-map", prev]
                use_hw = os.environ.get("YTC_HWACCEL") == "1"
                vcodec = "h264_videotoolbox" if use_hw else "libx264"
                cmd += ["-c:v", vcodec, "-preset", "fast", "-pix_fmt", "yuv420p", "-r", str(spec.fps), "-an"]
                if use_hw:
                    cmd += ["-b:v", spec.bitrate]
                else:
                    cmd += ["-crf", "22"]
                cmd += ["-threads", safe_ffmpeg_threads(), str(base)]
                with limiter.ffmpeg():
                    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
                log_tail = "\n".join(res.stderr.splitlines()[-20:])
            else:
                concat = self.temp_dir / "panels.txt"
                with open(concat, "w") as f:
                    for t in temp_vids:
                        f.write(f"file '{t}'\n")
                with limiter.ffmpeg():
                    res = subprocess.run([
                        "ffmpeg","-y","-f","concat","-safe","0","-i",str(concat),"-c","copy","-threads", safe_ffmpeg_threads(), str(base)
                    ], capture_output=True, text=True, check=True)
                log_tail = "\n".join(res.stderr.splitlines()[-20:])
            # subtitles burn (optional)
            vf_chain = []
            # Optional hook overlay for first seconds
            try:
                hook_text = (os.environ.get("YTC_HOOK_TEXT") or "").strip()
                hook_sec = float(os.environ.get("YTC_HOOK_SEC", "3") or "3")
            except Exception:
                hook_text, hook_sec = "", 3.0
            if hook_text:
                # sanitize drawtext input
                ht = hook_text.replace("'", "\'").replace(":", r"\:")
                # Slightly large font, centered at top with semi-transparent box
                hook_style = (
                    "drawtext=fontfile=/System/Library/Fonts/Arial.ttf:" 
                    f"text='{ht}':fontcolor=white:fontsize=48:x=(w-text_w)/2:y=80:"
                    "box=1:boxcolor=0x00000088:boxborderw=10:enable='between(t,0,"
                    f"{hook_sec:.2f})'"
                )
                vf_chain.append(hook_style)
            # For shorts, prioritize panel visuals over text: hide burned-in subs unless explicitly enabled
            short_allow_subs = os.environ.get("YTC_SHORT_SUBS", "0") == "1"
            if captions_file and captions_file.exists() and not (spec.format == "vertical" and not short_allow_subs):
                # Minimal, non-intrusive subtitle styling: small font, bottom center, generous margin
                fsize = 26 if spec.format == "vertical" else 30
                style = (
                    "FontName=Arial,"
                    f"FontSize={fsize},"
                    "Outline=3,Shadow=0,"
                    "Alignment=2,MarginV=80,MarginL=40,MarginR=40,"
                    "PrimaryColour=&HFFFFFF&,OutlineColour=&H202020&"
                )
                vf_chain.append(f"subtitles='{captions_file.as_posix()}:force_style={style}'")
            vf_chain.append("format=yuv420p")
            # audio chain: narration + optional bg music with sidechain ducking
            music_path, bg_vol, mood = self._select_music_for_panels(panels)
            cmd = ["ffmpeg","-y","-i",str(base)]
            has_narr = bool(audio_file and Path(audio_file).exists())
            has_music = bool(music_path and music_path.exists())
            if has_narr:
                cmd += ["-i", str(audio_file)]
            if has_music:
                cmd += ["-i", str(music_path)]
            if vf_chain:
                cmd += ["-vf", ",".join(vf_chain)]
            # Build audio filter_complex and explicit mapping to ensure audio presence
            afilters = []
            vmap = ["-map", "0:v:0"]
            amap = []
            if has_narr and has_music:
                # inputs: 0=video, 1=narr, 2=music (simple mix without sidechain for maximum compatibility)
                afilters.append("[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[n]")
                afilters.append(f"[2:a]volume={bg_vol}[m]")
                afilters.append("[n][m]amix=inputs=2:duration=first:dropout_transition=0.2[mix]")
                amap = ["-map", "[mix]"]
            elif has_narr:
                afilters.append("[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[norm]")
                amap = ["-map", "[norm]"]
            elif has_music:
                afilters.append(f"[1:a]volume={bg_vol}[bgonly]")
                amap = ["-map", "[bgonly]"]
            # Attach filter_complex if defined
            if afilters:
                cmd += ["-filter_complex", ";".join(afilters)]
            use_hw = os.environ.get("YTC_HWACCEL") == "1"
            vcodec = "h264_videotoolbox" if use_hw else "libx264"
            cmd += ["-c:v", vcodec, "-preset", "fast", "-pix_fmt", "yuv420p", "-r", str(spec.fps)]
            if use_hw:
                cmd += ["-b:v", spec.bitrate]
            else:
                cmd += ["-crf", "22"]
            if has_narr or has_music:
                cmd += ["-c:a","aac","-b:a", spec.audio_bitrate]
            # Explicit mapping for video and audio to avoid default-mapping pitfalls
            cmd += vmap
            if amap:
                cmd += amap
            # Enforce intended total duration to guard against timestamp drift
            cmd += ["-t", f"{total:.3f}"]
            # Do not force "-shortest" — keep full video duration even if audio ends earlier
            cmd += [str(final_output)]
            with limiter.ffmpeg():
                res = subprocess.run(cmd, capture_output=True, text=True, check=True)
            log_tail = "\n".join(res.stderr.splitlines()[-20:])
            return True, log_tail
        except subprocess.CalledProcessError as e:
            log_tail = "\n".join((e.stderr or "").splitlines()[-20:]) if isinstance(e.stderr, str) else ""
            return False, log_tail
        finally:
            for t in temp_vids:
                t.unlink(missing_ok=True)

    def render_one_demo(self, story: str, kind: str, title: str, beat_text: str, script_text: str, captions_file: Optional[Path], audio_file: Optional[Path]) -> Tuple[Path | None, str]:
        """High-level one-shot render used by API/CLI for demo."""
        spec = self.video_specs["short" if kind == "short" else ("medium" if kind == "medium" else "long")]
        # decide duration targets
        duration = 50.0 if kind == "short" else (6*60.0 if kind == "medium" else 2*60.0)
        # Keep long runs fast enough by limiting panel count for the demo (long-lite)
        min_panels = 5 if kind == "short" else (18 if kind == "medium" else 24)
        panels = self._ensure_story_panels(story, kind, title, beat_text, min_panels)
        out_dir = self.workspace_root / "data" / "outputs" / story.replace(" ", "_") / kind
        out_dir.mkdir(parents=True, exist_ok=True)
        final_mp4 = out_dir / "final.mp4"
        ok, log_tail = self.render_from_panels(panels, spec, duration, captions_file, audio_file, final_mp4)
        return (final_mp4 if ok and final_mp4.exists() else None), log_tail

    def assemble_video(self, content_piece: dict) -> Optional[Path]:
        """Main assembly function - creates complete video with panels and TTS"""
        content_type = content_piece.get("type", "short")
        filename = content_piece.get("filename", "unknown")

        # Create output directory for this content type
        type_dir = self.output_dir / content_type
        type_dir.mkdir(exist_ok=True)

        base_output = self.temp_dir / f"base_{Path(filename).stem}.mp4"
        final_output = type_dir / filename

        logger.info(f"Assembling {content_type} video: {filename}")

        assets = self.find_or_create_assets(content_piece)

        # Try panels first; fallback to kinetic text
        ok = self.assemble_panel_video(assets, content_piece, base_output)
        if not ok:
            if assets.script_file.exists():
                with open(assets.script_file) as f:
                    script_data = json.load(f)
                spec = self.video_specs[content_type]
                ok = self.create_kinetic_text_video(script_data, spec, base_output)
        if not ok:
            # Last resort simple fallback
            ok = self.create_simple_video(content_piece, final_output)
            return final_output if ok else None

        # Combine audio/intro
        ok = self.add_audio_and_intro(base_output, assets, content_piece, final_output)
        base_output.unlink(missing_ok=True)
        return final_output if ok else None

def main():
    """Assemble videos for latest plan and print evidence (audio + video)."""
    assembler = WeeklyVideoAssembler(Path.cwd())
    plans_dir = Path.cwd() / "data" / "plans"
    plan_files = list(plans_dir.glob("*.json"))
    if not plan_files:
        print("❌ No plans found; run weekly_planner.py first")
        return

    latest_plan = max(plan_files, key=lambda p: p.stat().st_mtime)
    with open(latest_plan) as f:
        plan = json.load(f)
    pieces = plan.get("pieces", [])
    print(f"🎬 Assembling videos for plan: {latest_plan} ({len(pieces)} pieces)")

    assembled = 0
    for piece in pieces:
        out = assembler.assemble_video(piece)
        if out and out.exists():
            # Probe video info
            cmd = [
                "ffprobe", "-v", "quiet", "-print_format", "json",
                "-show_format", "-show_streams", str(out)
            ]
            try:
                result = subprocess.run(cmd, capture_output=True, text=True, check=True)
                info = json.loads(result.stdout)
                video_stream = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
                vres = f"{video_stream['width']}x{video_stream['height']}" if video_stream else "?"
                vdur = float(info['format']['duration']) if 'format' in info and 'duration' in info['format'] else 0.0
                vsize = int(info['format']['size']) if 'format' in info and 'size' in info['format'] else out.stat().st_size
            except Exception:
                vres = "?"; vdur = 0.0; vsize = out.stat().st_size

            print(f"✅ Video: {out}")
            print(f"Resolution: {vres}  Duration: {vdur:.1f}s  Size: {vsize//1024}KB")

            # Print audio info if exists
            audio_path = (Path.cwd() / "data" / "audio" / f"{Path(piece['filename']).name}").with_suffix('.mp3')
            if audio_path.exists():
                try:
                    ares = subprocess.run([
                        "ffprobe", "-v", "quiet", "-print_format", "json",
                        "-show_format", str(audio_path)
                    ], capture_output=True, text=True, check=True)
                    ainfo = json.loads(ares.stdout)
                    adur = float(ainfo['format']['duration']) if 'format' in ainfo and 'duration' in ainfo['format'] else 0.0
                    asize = int(ainfo['format']['size']) if 'format' in ainfo and 'size' in ainfo['format'] else audio_path.stat().st_size
                except Exception:
                    adur = 0.0; asize = audio_path.stat().st_size
                print(f"🔊 Audio: {audio_path}  Duration: {adur:.1f}s  Size: {asize//1024}KB")
            assembled += 1

    print(f"🎉 Assembled videos: {assembled}/{len(pieces)}")

if __name__ == "__main__":
    main()