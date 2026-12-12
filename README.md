# About The Project
Create a Garmin compatible map image from the [Squadrats.com](http://www.squadrats.com/) kml file.

# Getting Started
## Prerequisites
| Tool | Version | Used for |
|---|---|---|
| [Python](https://www.python.org/) | 3.8 or newer | Running the script |
| [numpy](https://numpy.org/) | any recent | Python library: grid calculations |
| [shapely](https://shapely.readthedocs.io/) | 2.0 or newer | Python library: finding visited squares |
| Java | 8 or newer, any runtime (e.g. OpenJDK from your Linux distribution) | Running mkgmap and splitter |
| [mkgmap](https://www.mkgmap.org.uk/download/mkgmap.html) | r4924 tested | Creating the Garmin map |
| [splitter](https://www.mkgmap.org.uk/download/splitter.html) | r654 tested | Splitting big maps into several tiles |

The web GUI also needs PHP, and `process_jobs.sh` needs bash and `flock`.

## Installation
1. Clone the repo
```
git clone https://github.com/rankka74/Missing_squadrats.git
```
2. Install the Python libraries, either system wide or in a virtual environment
```
python3 -m venv venv
venv/bin/pip install numpy shapely
```
3. Download and uncompress [mkgmap](https://www.mkgmap.org.uk/download/mkgmap.html) and [splitter](https://www.mkgmap.org.uk/download/splitter.html) so that the jar files are at these paths, relative to the directory of `missing_squadrats.py`:
```
../ext/mkgmap-r4916/mkgmap.jar   (this folder name, whatever the mkgmap version)
../ext/splitter/splitter.jar
```
4. Modify path variables to match your system

# Usage
```
python3 missing_squadrats.py kml-file userID NWlon NWlat SElon SElat
```
## Example
```
python3 missing_squadrats.py squadrats-2026-02-01.kml Olli 24.859027260564833 60.220602974148186 24.947346246430854 60.197660629350736
```

# Roadmap
- [ ] Add optional grid for whole map area
- [ ] User configurable tile line color and width
- [ ] Add an option to make a map of squadrats (zoom level 14)

# Inspiration
- [How to create a tile grid overlay for the Garmin Edge based on VeloViewer unexplored tiles](https://peatfaerie.medium.com/how-to-create-a-tile-grid-overlay-for-the-garmin-edge-based-on-veloviewer-unexplored-tiles-5b36e7c401bd)
- [https://github.com/Myrtillus/arkiruudut](https://github.com/Myrtillus/arkiruudut)
- [https://colab.research.google.com/drive/1jU3_k32zwaM1d1ftZv-9XOaO_dHWCWr_](https://colab.research.google.com/drive/1jU3_k32zwaM1d1ftZv-9XOaO_dHWCWr_)
- [https://github.com/pailakka/mtk2garmin](https://github.com/pailakka/mtk2garmin)
- [https://www.mail-archive.com/mkgmap-dev@lists.mkgmap.org.uk/msg01125.html](https://www.mail-archive.com/mkgmap-dev@lists.mkgmap.org.uk/msg01125.html)
