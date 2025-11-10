<!-- Legacy README preserved for reference. Content may be malformed. -->
# Legacy README (preserved)

```````markdown
# 🎬 Weekly Comic Video Automation# Comics Catalog + Upload + Scheduling UI



**Transform comic storylines into scheduled YouTube content automatically**A production-grade system for creating motion comics content with strict policy enforcement and no DRM circumvention.



## 🚀 What This Does## 🚀 Quick Start



Input a single storyline (e.g., "Final Crisis") and this system automatically:**✅ VERIFIED WORKING: Double-click `oneclick/OneClick.app` to launch the entire application!**



- **Breaks down** the story into 7 daily shorts + 2-3 medium videos The one-click launcher will:

- **Generates scripts** with dramatic commentary and proper timing- ✅ Set up Python environment and dependencies

- **Creates videos** with format detection (1080x1920 shorts, 1920x1080 medium)- ✅ Configure frontend environment 

- **Schedules YouTube uploads** with SEO-optimized metadata- ✅ Start FastAPI backend (port 8787)

- **Provides evidence** tables with video IDs and scheduling confirmation- ✅ Start Next.js frontend (port 3000)

- ✅ Open your browser automatically

## ⚡ Quick Start- ✅ Provide health monitoring and logging



```bashNo terminal commands needed - just double-click and go! 🎉

# Install dependencies

pip install -r requirements.txt## 📋 System Requirements



# Run full automation for any comic storyline- **macOS** (for one-click launcher)

python weekly_automation.py "Final Crisis"- **Python 3.8+** - [Download from python.org](https://python.org)

- **Node.js 16+** (optional) - [Download from nodejs.org](https://nodejs.org)

# Or start the web interface- **FFmpeg** (optional, for video processing)

python weekly_automation.py --ui

# Then visit: http://localhost:8000/weekly## 🎯 Features

```

### 📚 Enhanced Catalog System

## 📋 System Components- **DC Comics**: Batman, Superman, Justice League, Green Lantern storylines

- **Marvel Comics**: Spider-Man, X-Men, Avengers, Daredevil arcs

### Core Automation Scripts- **Official Links**: Direct links to legal sources (DC.com, Comixology, Marvel.com)

- **`weekly_planner.py`** - Breaks storylines into scheduled content pieces- **Rich Metadata**: Reading orders, plot summaries, character information

- **`script_generator.py`** - Creates dramatic commentary with precise timing

- **`video_assembler.py`** - Generates format-correct videos with fallbacks### 🛡️ Policy Enforcement

- **`youtube_scheduler.py`** - Handles batch upload and scheduling- **Strict Validation**: Blocks any content downloading/fetching attempts

- **`weekly_automation.py`** - Master orchestration script- **License Verification**: Requires proof for commercial use

- **Commentary Mode**: Approved transformative use for DC/Marvel

### Web Interface- **Audit Logging**: Complete JSONL logs for legal compliance

- **`weekly_api.py`** - FastAPI backend for automation control

- **`ui/weekly.html`** - Professional automation control interface### 📅 Deterministic Scheduling

- **Calendar Generation**: Precise episode scheduling

## 🎯 Content Output- **Quality Presets**: Professional encoding settings

- **Seeding System**: Consistent, reproducible results

**DAILY SHORTS (7x)**- **Multi-mode Processing**: Today, upcoming, or full schedule

- Duration: 45-60 seconds

- Format: 1080x1920 (vertical for #Shorts)### 🏥 Health Monitoring

- Schedule: 9:00 AM daily- **Environment Checks**: Python, FFmpeg, OCR tools validation

- Style: Dramatic hooks and commentary- **Storage Monitoring**: Disk usage and access validation

- **System Diagnostics**: Comprehensive health reporting

**MEDIUM VIDEOS (2-3x)**

- Duration: 4-12 minutes  ## 🔧 Manual Setup (Advanced)

- Format: 1920x1080 (horizontal)

- Schedule: Strategic timing (12:00 PM, 5:00 PM)If you prefer command-line setup:

- Style: Deep analysis and breakdown

### Backend

## 📊 Evidence & Reporting```bash

# Setup Python environment

Every automation run generates:python3 -m venv .venv

- **Week plan JSON** with complete schedulingsource .venv/bin/activate

- **CSV upload report** with video IDs and URLspip install -r requirements.txt

- **Evidence table** showing all scheduled content

- **Automation summary** with completion metrics# Start FastAPI

uvicorn api.main:app --host 0.0.0.0 --port 8787 --reload

## 🔧 Configuration```



### YouTube Setup### Frontend

```bash```bash

# Add your YouTube API credentialscd frontend

configs/youtube_secrets.jsonnpm install

configs/youtube_credentials.picklenpm run dev -- --port 3000

``````



### Story Input### Scheduling Tools

```bash```bash

# Simple storyline input# Generate content calendar

python weekly_automation.py "Batman Year One"python scripts/content_calendar.py --plan-slug "your-plan" --output "schedule.csv"

python weekly_automation.py "Watchmen"

python weekly_automation.py "Kingdom Come"# Apply schedule

```python scripts/apply_schedule.py --calendar "schedule.csv" --plan-slug "your-plan" --mode "today"

```

## 🛡️ Robust Fallbacks

## 📁 Project Structure

- **Missing assets**: Automatic gradient backgrounds

- **YouTube auth issues**: Saves to pending for later upload```

- **Video failures**: Fallback content with proper formatting├── oneclick/

- **Never stalls**: Always produces schedulable content│   ├── OneClick.app           # 🖱️ Double-click to launch!

│   └── OneClick.command       # Bash launcher script

## 📱 Web Interface Features├── api/

│   ├── routes/

- **Real-time logs** of automation progress│   │   ├── health.py         # System health monitoring

- **Status monitoring** for each pipeline stage  │   │   └── plan.py           # Plan creation with policy enforcement

- **Evidence tables** with YouTube links│   └── main.py               # FastAPI application

- **One-click automation** from story input to scheduled uploads├── catalog/

│   └── seed/

## 🏗️ Project Structure│       ├── dc.json           # Enhanced DC Comics metadata

│       └── marvel.json       # Enhanced Marvel Comics metadata

```├── scripts/

Youtube_comics/│   ├── content_calendar.py   # Deterministic calendar generation

├── scripts/               # Core automation scripts│   └── apply_schedule.py     # Schedule execution

│   ├── weekly_planner.py     # Story breakdown & scheduling├── configs/

│   ├── script_generator.py   # Commentary generation│   └── presets/

│   ├── video_assembler.py    # Video creation with fallbacks│       └── justice_league.yaml  # Cinematic quality preset

│   ├── youtube_scheduler.py  # Upload & scheduling├── frontend/

│   └── youtube_upload.py     # YouTube API integration│   ├── pages/                # Next.js pages

├── ui/                    # Web interface│   ├── components/           # React components

│   └── weekly.html           # Automation control interface│   └── public/branding/      # App icons and branding

├── data/                  # Generated content└── logs/                     # Application logs

│   ├── plans/                # Week plans (JSON)```

│   ├── scripts/              # Generated scripts & captions

│   ├── outputs/              # Created videos## 🛡️ Legal Compliance

│   └── publish/              # Upload reports & evidence

├── assets/                # Fallback assets & resourcesThis system is designed with strict legal compliance:

├── configs/               # YouTube API & configuration

├── weekly_automation.py   # Master automation script- ❌ **No DRM circumvention** - metadata and commentary approach only

└── weekly_api.py         # Web interface backend- ❌ **No content downloading** - blocks illegal fetching attempts  

```- ✅ **License verification** - requires proof for commercial usage

- ✅ **Transformative use** - commentary mode for fair use

## 🎬 Example Usage- ✅ **Complete audit trails** - JSONL logging for compliance



```bash## 📊 API Endpoints

# Generate complete weekly automation for Final Crisis

python weekly_automation.py "Final Crisis"- `GET /health` - System health and diagnostics

- `POST /api/plans` - Create project plans with policy enforcement

# Output:- `GET /api/plans` - List all plans

# ✅ Week plan: 10 videos scheduled- `GET /api/catalog/dc` - DC Comics metadata

# ✅ Scripts: Generated with precise timing  - `GET /api/catalog/marvel` - Marvel Comics metadata

# ✅ Videos: Created with proper formats

# ✅ Uploads: Scheduled for YouTube publication## 🎬 Quality Presets

# 📊 Evidence: Complete tracking table

```Professional encoding presets available:

- **Justice League**: Cinematic quality (1080p, high bitrate)

**Built for comic content creators who want reliable, automated weekly YouTube publishing.**- **High Quality**: Standard production settings
- **Web Optimized**: Balanced quality and file size

## 🚨 Troubleshooting

### Port Conflicts
If you see "Port already in use" errors:
1. Close any applications using ports 3000 or 8787
2. Try again with the OneClick launcher

### Python Issues
If Python setup fails:
1. Install Python 3.8+ from [python.org](https://python.org)
2. Ensure Python is in your PATH
3. Try running OneClick launcher again

### Frontend Issues
If the frontend doesn't start:
1. Install Node.js from [nodejs.org](https://nodejs.org)
2. Delete `frontend/node_modules` and try again

### Logs and Debugging
Check these log files for details:
- `logs/oneclick.log` - Launcher logs
- `logs/backend.log` - FastAPI logs  
- `logs/frontend.log` - Next.js logs
- `logs/schedule_*.jsonl` - Scheduling execution logs

## 🏆 Production Ready

This system is production-ready with:
- ✅ Comprehensive error handling
- ✅ Health monitoring and diagnostics
- ✅ Deterministic behavior with seeding
- ✅ Professional quality presets
- ✅ Complete audit trails
- ✅ Legal compliance framework
- ✅ One-click deployment

---

**🎬 Ready to create amazing comics content? Double-click `oneclick/OneClick.app` and get started!**

```````
