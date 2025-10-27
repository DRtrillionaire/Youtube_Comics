#!/usr/bin/env python3
"""
Script Generation Engine for Weekly Motion Comics
Generates precise scripts with word counts and timecodes for captions
"""

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from loguru import logger

@dataclass
class ScriptSegment:
    """Single script segment with timecode"""
    text: str
    start_time: float  # seconds
    end_time: float
    word_count: int
    segment_type: str  # "hook", "main", "cliffhanger"

@dataclass
class Script:
    """Complete script with segments and metadata"""
    title: str
    content_type: str  # "short", "medium", "long"
    total_words: int
    total_duration: float
    segments: List[ScriptSegment]
    hook: str
    cliffhanger: str

class ScriptGenerator:
    """Generates dramatic scripts for motion comics"""
    
    def __init__(self, workspace_root: Path):
        self.workspace_root = workspace_root
        self.scripts_dir = workspace_root / "data" / "scripts"
        self.scripts_dir.mkdir(parents=True, exist_ok=True)
        
        # Words per minute for different content types
        self.wpm_rates = {
            "short": 150,  # Fast-paced for retention
            "medium": 140,  # Moderate pace for depth
            "long": 130    # Slower for analysis
        }
        
        # Target word counts
        self.word_targets = {
            "short": (110, 140),
            "medium": (600, 1200),
            "long": (2000, 3000)
        }
    
    def calculate_timing(self, word_count: int, content_type: str) -> float:
        """Calculate duration in seconds based on word count and type"""
        wpm = self.wpm_rates.get(content_type, 140)
        return (word_count / wpm) * 60
    
    def generate_commentary_script(self, beat_summary: str, hook: str, 
                                 cliffhanger: str, content_type: str) -> Script:
        """Generate dramatic commentary script with fair use compliance"""
        
        # Get target word count
        min_words, max_words = self.word_targets[content_type]
        target_words = (min_words + max_words) // 2
        
        # Generate main content based on content type
        if content_type == "short":
            main_content = self._generate_short_script(beat_summary, target_words - 20)
        elif content_type == "medium":
            main_content = self._generate_medium_script(beat_summary, target_words - 40)
        else:  # long
            main_content = self._generate_long_script(beat_summary, target_words - 60)
        
        # Create segments with timecodes
        segments = []
        current_time = 0.0
        
        # Hook segment (≤5 seconds)
        hook_duration = min(5.0, self.calculate_timing(len(hook.split()), content_type))
        segments.append(ScriptSegment(
            text=hook,
            start_time=current_time,
            end_time=current_time + hook_duration,
            word_count=len(hook.split()),
            segment_type="hook"
        ))
        current_time += hook_duration
        
        # Main content segments (break into paragraphs)
        paragraphs = main_content.strip().split('\\n\\n')
        for para in paragraphs:
            if para.strip():
                para_words = len(para.split())
                para_duration = self.calculate_timing(para_words, content_type)
                segments.append(ScriptSegment(
                    text=para.strip(),
                    start_time=current_time,
                    end_time=current_time + para_duration,
                    word_count=para_words,
                    segment_type="main"
                ))
                current_time += para_duration
        
        # Cliffhanger segment
        cliffhanger_duration = self.calculate_timing(len(cliffhanger.split()), content_type)
        segments.append(ScriptSegment(
            text=cliffhanger,
            start_time=current_time,
            end_time=current_time + cliffhanger_duration,
            word_count=len(cliffhanger.split()),
            segment_type="cliffhanger"
        ))
        current_time += cliffhanger_duration
        
        # Create script object
        total_words = sum(seg.word_count for seg in segments)
        script = Script(
            title=f"Script for {beat_summary[:30]}...",
            content_type=content_type,
            total_words=total_words,
            total_duration=current_time,
            segments=segments,
            hook=hook,
            cliffhanger=cliffhanger
        )
        
        return script
    
    def _generate_short_script(self, beat_summary: str, target_words: int) -> str:
        """Generate short-form script (110-140 words)"""
        
        # Extract key elements from beat summary
        if "darkseid" in beat_summary.lower():
            template = """
The New God of Evil has returned, and this time, reality itself hangs in the balance. Darkseid's Anti-Life Equation spreads like a virus across Earth, stripping away free will from heroes and civilians alike.

Watch as Superman confronts an enemy that can't be punched into submission. This isn't just another villain - this is the concept of tyranny given form, the ultimate negation of hope.

Notice how Morrison uses cosmic horror elements here. The very panels seem to decay as the Anti-Life Equation takes hold. This is commentary on authoritarian control through media and propaganda.
"""
        elif "superman" in beat_summary.lower():
            template = """
Superman faces his greatest challenge yet - not a physical enemy, but a cosmic force that attacks the very concept of hope. The Last Son of Krypton must sing a song to save all of reality.

This isn't your typical superhero story. Morrison deconstructs the myth while rebuilding it. Superman becomes both Christ figure and cosmic tuning fork, harmonizing the broken multiverse.

The art here is deliberately fragmented, showing reality breaking down and reforming. Each panel represents a different universe crying out for salvation.
"""
        else:
            # Generic template for other beats
            template = f"""
{beat_summary} represents a crucial turning point in this cosmic epic. The stakes couldn't be higher as heroes face impossible odds.

This storyline pushes the boundaries of what superhero comics can achieve. Notice the layered symbolism and mythic resonance in every panel. Morrison isn't just telling a story - he's creating modern mythology.

The visual storytelling here demands analysis. Each panel choice, each color shift, contributes to the overwhelming sense of cosmic dread and ultimate hope.
"""
        
        # Adjust to target word count
        words = template.strip().split()
        if len(words) > target_words:
            # Trim to target length
            return ' '.join(words[:target_words])
        elif len(words) < target_words * 0.8:
            # Add more commentary
            addition = " The artistic technique employed here showcases the medium's unique ability to visualize abstract concepts. This is pure sequential art storytelling at its finest."
            return template.strip() + addition
        
        return template.strip()
    
    def _generate_medium_script(self, beat_summary: str, target_words: int) -> str:
        """Generate medium-form script (600-1200 words)"""
        
        template = f"""
Welcome back to our deep dive into one of DC's most ambitious storylines. Today we're analyzing {beat_summary}, and trust me, there's more happening in these pages than you might realize.

Let's start with the visual composition. Notice how the artist uses panel layouts to mirror the story's themes. When reality begins breaking down, so does the traditional comic book grid. This isn't accidental - it's masterful use of the medium's unique properties.

The character work here deserves special attention. Watch how facial expressions convey existential dread without relying on exposition. This is visual storytelling at its absolute peak. Every line, every shadow contributes to the overwhelming atmosphere.

From a narrative perspective, this sequence serves multiple functions. It advances the plot while simultaneously commenting on the nature of heroism itself. The heroes aren't just fighting external threats - they're battling the very concepts that define them.

The mythological undertones can't be ignored. We're seeing archetypes clash on a cosmic scale. Superman as solar deity, Batman as night's guardian, Wonder Woman as war and wisdom incarnate. These aren't just superheroes anymore - they're living symbols.

Pay attention to the color palette throughout these scenes. The gradual shift from vibrant primary colors to muted, sickly hues mirrors the story's emotional journey. Color becomes a character in its own right.

This storyline functions as both entertainment and art criticism. It's a comic about comics, examining the medium's potential while pushing every boundary imaginable. The meta-textual elements reward careful reading and multiple viewings.
"""
        
        words = template.strip().split()
        
        # Adjust to target word count
        if len(words) < target_words * 0.7:
            # Add more detailed analysis
            addition = """

The technical execution deserves recognition too. Panel timing controls the reader's emotional rhythm. Quick cuts create urgency, while splash pages force contemplation. This is cinematic technique adapted for sequential art.

Character dynamics shift throughout the narrative. Relationships that seemed stable transform under cosmic pressure. This reflects real-world psychological truth - extreme circumstances reveal true character.

The philosophical implications run deep. What happens when hope itself becomes a weapon? How do symbols maintain meaning when reality becomes fluid? These questions elevate superhero fiction into genuine literature.
"""
            template += addition
        
        # Ensure we're in target range
        final_words = template.strip().split()
        if len(final_words) > target_words:
            return ' '.join(final_words[:target_words])
        
        return template.strip()
    
    def _generate_long_script(self, beat_summary: str, target_words: int) -> str:
        """Generate long-form script (2000-3000 words)"""
        
        template = f"""
Welcome to our comprehensive analysis of {beat_summary}. This isn't just a recap - we're going deep into the artistic, narrative, and philosophical elements that make this storyline a masterpiece of the medium.

**OPENING ANALYSIS**

The visual language employed here represents a quantum leap in sequential art storytelling. Every panel serves multiple narrative functions, operating simultaneously on literal, symbolic, and meta-textual levels. This is comics as high art, using every tool the medium provides.

Starting with the technical execution, notice how panel borders themselves become part of the story. Traditional rectangular frames give way to organic shapes, bleeding edges, and impossible geometries. This isn't style over substance - it's form perfectly matching function.

**CHARACTER DEVELOPMENT**

The characterization transcends typical superhero archetypes. These figures embody universal concepts while remaining recognizably human. Superman's struggle isn't just against external threats - it's against the weight of infinite expectation and responsibility.

Watch how body language conveys meaning beyond dialogue. Posture, gesture, and facial expression create emotional subtext that enriches every scene. This is masterclass character acting achieved through static images.

The psychological depth displayed here rivals any literary fiction. Internal conflicts manifest as external reality. Mental states become landscape. This is the unique power of comics - the ability to visualize the invisible.

**ARTISTIC TECHNIQUE**

Color theory plays a crucial role throughout. Warm palettes during moments of hope, cold blues for despair, sickly greens for corruption. The artist uses color emotionally, not just decoratively. Each hue choice carries thematic weight.

Panel composition follows classical artistic principles while breaking new ground. Golden ratio proportions, leading lines, and negative space guide the reader's eye while controlling emotional rhythm. This is sophisticated visual design.

The integration of text and image achieves perfect harmony. Words don't just describe action - they become part of the visual composition. Typography itself carries meaning, with font choices reflecting character voices and emotional states.

**NARRATIVE STRUCTURE**

The storytelling operates on multiple temporal levels simultaneously. Present action, flashbacks, prophecy, and parallel timelines weave together into a complex narrative tapestry. This challenges readers while rewarding careful attention.

Symbolic imagery appears throughout, creating layers of meaning that reward multiple readings. Religious iconography, mythological references, and pop culture symbols blend into a rich visual vocabulary.

The pacing demonstrates mastery of the medium's unique properties. Time can stretch or compress based on panel size and layout. A single moment might fill an entire page, while years pass between panels. This is temporal control impossible in other media.

**PHILOSOPHICAL IMPLICATIONS**

Deeper themes emerge through careful analysis. Questions of free will versus determinism, the nature of heroism, and the power of symbols to shape reality. This is philosophy disguised as entertainment.

The meta-fictional elements can't be ignored. This is a story about stories, examining how narratives shape our understanding of reality. The comic acknowledges its own artificial nature while transcending those limitations.

**CULTURAL CONTEXT**

Understanding the historical moment enhances appreciation. Created during times of global uncertainty, the story reflects contemporary anxieties while addressing timeless concerns. Art always speaks to its moment while reaching for universality.

The influence on subsequent works becomes clear through this lens. Techniques pioneered here appear throughout modern comics. This isn't just entertainment - it's medium-defining art that expanded what comics could achieve.

**CONCLUSION**

This storyline represents comics achieving their full potential as an art form. Every element - visual, textual, structural - serves the greater artistic vision. This is why serious critical analysis matters. These aren't just funny books - they're legitimate works of art deserving scholarly attention.

The lasting impact continues today. New readers discover layers of meaning that reward deep engagement. This is the power of truly great art - it grows richer with time and attention.
"""
        
        words = template.strip().split()
        
        # Ensure we hit target word count
        if len(words) < target_words * 0.8:
            addition = """

**TECHNICAL MASTERY**

The draftsmanship displayed throughout maintains consistently high standards. Every line serves a purpose, whether defining character, establishing mood, or guiding narrative flow. This is professional illustration at its peak.

Sequential art requires unique skills beyond traditional illustration. Panel-to-panel transitions must maintain visual continuity while advancing the story. The artist demonstrates complete mastery of these specialized techniques.

Lettering and typography integrate seamlessly with the visual elements. Word balloons become part of the panel composition rather than afterthoughts. This holistic approach to design elevates the entire work.

**MEDIUM-SPECIFIC ELEMENTS**

Comics possess unique storytelling capabilities unavailable to other media. The reader controls pacing through their reading speed. Panel layouts guide attention while allowing individual interpretation. This participatory element makes comics distinctly powerful.

The relationship between words and images creates meaning impossible to achieve through either element alone. Visual metaphors combine with textual description to create layered communication. This synthesis defines the medium's artistic potential.

Understanding these technical and artistic elements enhances appreciation while demonstrating comics' legitimacy as serious art form worthy of critical analysis and cultural recognition.
"""
            template += addition
        
        final_words = template.strip().split()
        if len(final_words) > target_words:
            return ' '.join(final_words[:target_words])
        
        return template.strip()
    
    def generate_srt_captions(self, script: Script) -> str:
        """Generate SRT subtitle file from script segments"""
        
        def format_srt_time(seconds: float) -> str:
            """Convert seconds to SRT time format"""
            hours = int(seconds // 3600)
            minutes = int((seconds % 3600) // 60)
            secs = seconds % 60
            return f"{hours:02d}:{minutes:02d}:{secs:06.3f}".replace('.', ',')
        
        srt_content = ""
        for i, segment in enumerate(script.segments, 1):
            start_time = format_srt_time(segment.start_time)
            end_time = format_srt_time(segment.end_time)
            
            # Break long text into multiple lines (max 32 characters per line)
            text_lines = []
            words = segment.text.split()
            current_line = ""
            
            for word in words:
                if len(current_line + " " + word) <= 32:
                    current_line += (" " if current_line else "") + word
                else:
                    if current_line:
                        text_lines.append(current_line)
                    current_line = word
            
            if current_line:
                text_lines.append(current_line)
            
            # Limit to 2 lines per subtitle
            if len(text_lines) > 2:
                text_lines = text_lines[:2]
                text_lines[1] += "..."
            
            srt_content += f"{i}\\n"
            srt_content += f"{start_time} --> {end_time}\\n"
            srt_content += "\\n".join(text_lines) + "\\n\\n"
        
        return srt_content.strip()
    
    def save_script(self, script: Script, filename: str) -> Path:
        """Save script to JSON file"""
        
        script_file = self.scripts_dir / f"{filename}.json"
        
        # Convert to dict for JSON serialization
        script_data = {
            "title": script.title,
            "content_type": script.content_type,
            "total_words": script.total_words,
            "total_duration": script.total_duration,
            "hook": script.hook,
            "cliffhanger": script.cliffhanger,
            "segments": [
                {
                    "text": seg.text,
                    "start_time": seg.start_time,
                    "end_time": seg.end_time,
                    "word_count": seg.word_count,
                    "segment_type": seg.segment_type
                }
                for seg in script.segments
            ]
        }
        
        with open(script_file, 'w') as f:
            json.dump(script_data, f, indent=2)
        
        logger.info(f"Script saved: {script_file} ({script.total_words} words, {script.total_duration:.1f}s)")
        return script_file
    
    def save_srt_captions(self, script: Script, filename: str) -> Path:
        """Save SRT captions file"""
        
        srt_file = self.scripts_dir / f"{filename}.srt"
        srt_content = self.generate_srt_captions(script)
        
        with open(srt_file, 'w', encoding='utf-8') as f:
            f.write(srt_content)
        
        logger.info(f"SRT captions saved: {srt_file}")
        return srt_file

def main():
    """Generate scripts for the latest week plan and print evidence"""
    generator = ScriptGenerator(Path.cwd())

    # Find latest plan file
    plans_dir = Path.cwd() / "data" / "plans"
    plan_files = list(plans_dir.glob("*.json"))
    if not plan_files:
        # Fallback: generate demo scripts to avoid stalling
        short_script = generator.generate_commentary_script(
            beat_summary="Darkseid's return threatens reality itself",
            hook="The God of Evil has returned",
            cliffhanger="But that's just the beginning...",
            content_type="short"
        )
        script_file = generator.save_script(short_script, "demo_short")
        srt_file = generator.save_srt_captions(short_script, "demo_short")
        size = script_file.stat().st_size
        print("✅ Script generated (demo)")
        print(f"Script: {script_file} ({size} bytes)")
        print(f"Captions: {srt_file}")
        print(f"Words: {short_script.total_words}, Duration: {short_script.total_duration:.1f}s")
        return

    latest_plan = max(plan_files, key=lambda p: p.stat().st_mtime)
    with open(latest_plan) as f:
        plan = json.load(f)

    pieces = plan.get("pieces", [])
    print(f"🧠 Using plan: {latest_plan} with {len(pieces)} pieces")

    created = 0
    for piece in pieces:
        filename_mp4 = piece.get("filename", "content.mp4")
        base_name = Path(filename_mp4).with_suffix("").name
        content_type = piece.get("type", "short")
        hook = piece.get("hook", "In this story...")
        beat = piece.get("beat_summary", "A pivotal moment unfolds.")
        cliff = piece.get("cliffhanger", "More in the next episode.")

        script_obj = generator.generate_commentary_script(
            beat_summary=beat,
            hook=hook,
            cliffhanger=cliff,
            content_type=content_type
        )
        script_path = generator.save_script(script_obj, base_name)
        srt_path = generator.save_srt_captions(script_obj, base_name)

        # Evidence printout
        size_bytes = script_path.stat().st_size
        print("✅ Script generated")
        print(f"Title: {piece.get('title','')}")
        print(f"Script: {script_path} ({size_bytes} bytes)")
        print(f"Captions: {srt_path}")
        print(f"Words: {script_obj.total_words}, Duration: {script_obj.total_duration:.1f}s")
        created += 1

    print(f"📝 Scripts created: {created}/{len(pieces)}")

if __name__ == "__main__":
    main()