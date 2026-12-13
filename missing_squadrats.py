# 0,5k 1.4s python3 missing_squadrats.py squadrats-2026-02-01.kml Olli 24.859027260564833 60.220602974148186 24.947346246430854 60.197660629350736
# 5k 1.3s python3 missing_squadrats.py squadrats-2026-02-01.kml Olli 24.770523773101576 60.24742687505427 25.038256873130614 60.17788619144401
# 50k 2.5s python3 missing_squadrats.py squadrats-2026-02-01.kml Olli 24.52973612516265 60.310623797012106 25.341351115397025 60.099768666739884
# 350k 14s python3 missing_squadrats.py squadrats-2026-02-01.kml Olli 23.915899293552584 60.620612278297 26.103576753669447 60.02911120290123
# 1050k 14s python3 missing_squadrats.py squadrats-2026-02-01.kml Olli 23.18334864383624 60.89758612807452 26.992316334266196 59.869643254202145
# 2101k 14s python3 missing_squadrats.py squadrats-2026-02-01.kml Olli 22.392745132218305 61.10414236956497 27.779438898665266 59.6502656664513

import sys
import os
import time
import math
import re
import numpy
import shapely
from shapely.geometry import Polygon
import datetime
from pathlib import Path
import shutil
import subprocess

# mkgmap and splitter run fine with a small heap; without a limit Java grows
# towards a quarter of the machine's memory.
JAVA_HEAP = "-Xmx256m"

# Maps with more nodes than this are split into several mkgmap tiles.
# One mkgmap tile fails (AssertionError: 65536) at about 600000 nodes, and
# sooner when the map is wide, because long lines are cut into more pieces.
# 400000 leaves a safety margin.
MAX_TILE_NODES = 400000

# https://wiki.openstreetmap.org/wiki/Slippy_map_tilenames
def deg2num(lat_deg, lon_deg, zoom):
  lat_rad = math.radians(lat_deg)
  n = 2.0 ** zoom
  xtile = int((lon_deg + 180.0) / 360.0 * n)
  ytile = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
  return (xtile, ytile)

# https://wiki.openstreetmap.org/wiki/Slippy_map_tilenames
# This returns the NW-corner of the square. Use the function with xtile+1 and/or ytile+1 to get the other corners. With xtile+0.5 & ytile+0.5 it will return the center of the tile.   
def num2deg(xtile, ytile, zoom):
  n = 2.0 ** zoom
  lon_deg = xtile / n * 360.0 - 180.0
  lat_rad = math.atan(math.sinh(math.pi * (1 - 2 * ytile / n)))
  lat_deg = math.degrees(lat_rad)
  return (lat_deg, lon_deg)

def readKmlFile(kmlFilePath):
  with open(kmlFilePath) as f:
    data = f.read()
    if zoom == 17:
      data = data.split("<name>squadratinhos</name>")[1].split("<name>ubersquadrat</name>")[0].splitlines()
    elif zoom == 14:
      data = data.split("<name>squadrats</name>")[1].split("<name>squadratinhos</name>")[0].splitlines()
  return data

def gridAxes(gridNW, gridSE, zoom):
  # Squares are columns x = gridNW[0] .. gridSE[0] - 1 and rows
  # y = gridNW[1] - 1 .. gridSE[1] - 2 (the row offset matches the original
  # MultiPoint implementation, which used tile centres at y - 0.5).
  # Returns the square edge coordinates and the square centre coordinates.
  cols = range(gridNW[0], gridSE[0])
  rows = range(gridNW[1] - 1, gridSE[1] - 1)
  lonEdges = [num2deg(x, 0, zoom)[1] for x in range(cols.start, cols.stop + 1)]
  latEdges = [num2deg(0, y, zoom)[0] for y in range(rows.start, rows.stop + 1)] # north to south
  lonCenters = numpy.array([num2deg(x + 0.5, 0, zoom)[1] for x in cols])
  latCenters = numpy.array([num2deg(0, y + 0.5, zoom)[0] for y in rows])
  return lonEdges, latEdges, lonCenters, latCenters

def parseCoordinates(text):
  # "lon,lat lon,lat ..." -> [(lon, lat), ...]
  coords = []
  for pair in text.split():
    values = pair.split(",")
    coords.append((float(values[0]), float(values[1])))
  return coords

def readPolygons(data):
  # Yields (exterior, holes) of every visited area polygon in the kml data.
  data = data[0].split("<MultiGeometry>")[1].split("</MultiGeometry>")[0] # Crop the data
  for polygonText in data.split("</Polygon><Polygon>"): # Split data into polygons
    outer = polygonText.split("<outerBoundaryIs>")
    if len(outer) < 2:
      continue
    exterior = parseCoordinates(outer[1].split("<coordinates>")[1].split("</coordinates>")[0])
    holes = [parseCoordinates(part.split("<coordinates>")[1].split("</coordinates>")[0])
             for part in polygonText.split("<innerBoundaryIs>")[1:]]
    yield exterior, holes

def markVisited(polygons, lonCenters, latCenters):
  # One flag per square (rows north to south, columns west to east). A square
  # is visited when its centre is inside or on the edge of a visited polygon.
  # Each polygon is only tested against the squares inside its bounding box.
  visited = numpy.zeros((len(latCenters), len(lonCenters)), dtype=bool)
  latAscending = latCenters[::-1]
  rowCount = len(latCenters)
  for exterior, holes in polygons:
    if len(exterior) < 3:
      continue
    lons = [c[0] for c in exterior]
    lats = [c[1] for c in exterior]
    c0 = numpy.searchsorted(lonCenters, min(lons), side="left")
    c1 = numpy.searchsorted(lonCenters, max(lons), side="right")
    r0 = rowCount - numpy.searchsorted(latAscending, max(lats), side="right")
    r1 = rowCount - numpy.searchsorted(latAscending, min(lats), side="left")
    if c0 >= c1 or r0 >= r1:
      continue
    polygon = Polygon(exterior, holes=holes)
    shapely.prepare(polygon)
    lonGrid, latGrid = numpy.meshgrid(lonCenters[c0:c1], latCenters[r0:r1])
    visited[r0:r1, c0:c1] |= shapely.intersects_xy(polygon, lonGrid, latGrid)
  return visited

def runs(edges):
  # For each row of a boolean array, the [start, end) column ranges of
  # consecutive True values. Returns (row, start, end) arrays, row-major.
  padded = numpy.zeros((edges.shape[0], edges.shape[1] + 2), dtype=numpy.int8)
  padded[:, 1:-1] = edges
  step = numpy.diff(padded, axis=1)
  rows, starts = numpy.nonzero(step == 1)
  _, ends = numpy.nonzero(step == -1)
  return rows, starts, ends

def writeGridLines(visited, lonEdges, latEdges, zoom, osmFilePath):
  # Draws the outline of every unvisited square, merging the edges into the
  # longest possible straight lines: one line per continuous run of edges
  # along each grid line. An edge is drawn when the square on either side of
  # it is unvisited, so the result looks the same as drawing every square
  # separately, with a fraction of the nodes and ways.
  # Ids ascend through the file, as splitter requires.
  tagType = "squadrats" if zoom == 14 else "squadratinhos"
  unvisited = ~visited
  rowCount, colCount = unvisited.shape
  # Horizontal edges: hEdges[b, c] is the edge on grid line b (latEdges[b])
  # along the top of square row b, column c.
  hEdges = numpy.zeros((rowCount + 1, colCount), dtype=bool)
  hEdges[:-1] |= unvisited
  hEdges[1:] |= unvisited
  # Vertical edges: vEdges[b, r] is the edge on grid line b (lonEdges[b])
  # along the left of square column b, row r.
  vEdges = numpy.zeros((colCount + 1, rowCount), dtype=bool)
  vEdges[:-1] |= unvisited.T
  vEdges[1:] |= unvisited.T
  del unvisited
  hLine, hStart, hEnd = runs(hEdges)
  del hEdges
  vLine, vStart, vEnd = runs(vEdges)
  del vEdges
  count = len(hLine) + len(vLine)
  nodeBase = -4306537 - 2 * count
  wayBase = -807654 - count
  lonText = [str(v) for v in lonEdges]
  latText = [str(v) for v in latEdges]
  with open(osmFilePath, "w") as f:
    f.write("<?xml version='1.0' encoding='UTF-8'?>\n")
    f.write("<osm version='0.6' upload='false' generator='JOSM'>\n")
    n = nodeBase
    lines = []
    for b, c0, c1 in zip(hLine.tolist(), hStart.tolist(), hEnd.tolist()):
      lat = latText[b]
      lines.append("  <node id='" + str(n) + "' lat='" + lat + "' lon='" + lonText[c0] + "' />\n"
                   "  <node id='" + str(n + 1) + "' lat='" + lat + "' lon='" + lonText[c1] + "' />\n")
      n += 2
    for b, r0, r1 in zip(vLine.tolist(), vStart.tolist(), vEnd.tolist()):
      lon = lonText[b]
      lines.append("  <node id='" + str(n) + "' lat='" + latText[r0] + "' lon='" + lon + "' />\n"
                   "  <node id='" + str(n + 1) + "' lat='" + latText[r1] + "' lon='" + lon + "' />\n")
      n += 2
    f.write("".join(lines))
    lines = []
    for k in range(count):
      n = nodeBase + 2 * k
      lines.append("  <way id='" + str(wayBase + k) + "'>\n"
                   "    <nd ref='" + str(n) + "' />\n"
                   "    <nd ref='" + str(n + 1) + "' />\n"
                   "    <tag k='type' v='" + tagType + "' />\n  </way>\n")
    f.write("".join(lines))
    f.write("</osm>\n")
  return count

def readMapName():
  with open(logFilePath + "mapName.txt", "r") as f:
    lastLine = f.readlines()[-1]
  return lastLine

def writeMkgmapStyleTyp(lineWeight, lineColor, script_dir, zoom):
  if zoom == 14:
    lineType = "0x010f1e"
  elif zoom == 17:
    lineType = "0x010f1f"
  mkgmapStyle = ["<<<version>>>",
"0",
"<<<info>>>",
"version : 1.0",
"<<<options>>>",
"<<<lines>>>",
"type=squadratinhos [0x010f1f resolution 20]",
"type=squadrats [0x010f1e resolution 20]",
"type=grid [0x1f resolution 20]"]

  typTxt = ["[_line]",
"Type=" + lineType,
"UseOrientation=N",
"LineWidth=" + lineWeight,
"Xpm=\"0 0 1 0\"",
"\"a c " + lineColor + "\"",
"FontStyle=NoLabel",
"[end]"]

  with open(script_dir + "mkgmap.style", 'w') as file:
    data_to_write = '\n'.join(mkgmapStyle)
    file.write(data_to_write)

  with open(script_dir + "sq.txt", 'w') as file:
    data_to_write = '\n'.join(typTxt)
    file.write(data_to_write)
  return

def osm2img(nodeCount):
  # Create output dir
  dateNow = datetime.datetime.now()
  dir = dateNow.strftime("%Y%m%d")
  abs_dir_path = Path(__file__).parent.parent.parent / dir
  try: 
    os.mkdir(abs_dir_path) 
  except OSError as error: 
    print(error) 
  abs_osmfile_path = abs_dir_path / "newsquadrats.osm"
  # Read mapname plus 1
  mapName = int(readMapName().split(",")[-1].replace("\n", " ")) + 1

  shutil.move("newsquadrats.osm", abs_osmfile_path)

# Create Garmin map
# https://peatfaerie.medium.com/how-to-create-a-tile-grid-overlay-for-the-garmin-edge-based-on-veloviewer-unexplored-tiles-5b36e7c401bd
  abs_mkgmapfile_path = Path(abs_dir_path).parent / "src" / "ext" / "mkgmap-r4916" / "mkgmap.jar"
  mkgmap_output_path = "--output-dir=" + str(abs_dir_path)
#  mkgmap_family_id = "--family-id=" + str(int(dir) - 20200000)
  mkgmap_family_id = "--family-id=" + str(mapName - 10000000)
  if zoom == 14:
    mkgmap_description = "--description=" + "sq-big-" + str(int(dir)) + "-" + userName
    new_name_file = "sq-big-" + str(int(dir)) + "-" + userName + ".img"
  elif zoom == 17:
    mkgmap_description = "--description=" + "sq-small-" + str(int(dir)) + "-" + userName
    new_name_file = "sq-small-" + str(int(dir)) + "-" + userName + ".img"
  mkgmap_mapname = "--mapname=" + str(mapName)
  mkgmap_overview_mapnumber = "--overview-mapnumber=" + str(int(dir) + 43040000 - 1)
  mkgmap_config_path = "--read-config=" + str(missing_squadrats_dir) + "config.txt"
  mkgmap_typ_path = str(missing_squadrats_dir) + "sq.txt"
  mkgmap_style_path = "--style-file=" + str(missing_squadrats_dir) + "mkgmap.style"

  # A single mkgmap tile has a size limit (16 MB RGN section), so a map with
  # more nodes than fit in one tile is first split into several tiles. Tiles
  # are numbered mapName, mapName+1, ... and mkgmap combines them into one
  # gmapsupp.img. Smaller maps go to mkgmap directly as a single tile.
  if nodeCount > MAX_TILE_NODES:
    abs_splitterfile_path = Path(abs_dir_path).parent / "src" / "ext" / "splitter" / "splitter.jar"
    splitter_cmd = ["java", JAVA_HEAP, "-jar", str(abs_splitterfile_path), "--max-nodes=" + str(MAX_TILE_NODES), "--mapid=" + str(mapName), "--output=pbf", "--output-dir=" + str(abs_dir_path), str(abs_osmfile_path)]
    print(splitter_cmd)
    subprocess.run(splitter_cmd, check=True)
    tileFiles = sorted(str(p) for p in abs_dir_path.glob("[0-9]" * 8 + ".osm.pbf"))
  else:
    tileFiles = [str(abs_osmfile_path)]
  print('Number of map tiles: ', len(tileFiles))

  mkgmap_cmd = ["java", JAVA_HEAP, "-ea", "-jar", str(abs_mkgmapfile_path), "--transparent", "--gmapsupp", mkgmap_family_id, mkgmap_mapname, mkgmap_overview_mapnumber, mkgmap_style_path, mkgmap_description, mkgmap_output_path] + tileFiles + [mkgmap_typ_path]
  print(mkgmap_cmd)
  subprocess.run(mkgmap_cmd, check=True)
  # Reserve every tile number used so the next map does not reuse them.
  mapName += len(tileFiles) - 1
# Rename map file
  old_name = abs_dir_path / "gmapsupp.img"
  new_name = abs_dir_path / new_name_file
  os.rename(old_name, new_name)
  new_img_dir = missing_squadrats_dir + "../../www/missing_squadrats/img/"
  shutil.copy(new_name, new_img_dir)
  return mapName

# https://www.geeksforgeeks.org/append-text-or-lines-to-a-file-in-python/
def append_text_to_file(file_path, text_to_append):
  try:
    with open(file_path, 'a') as file:
      file.write("\n" + text_to_append)
    # print('Text appended to {file_path} successfully')
  except Exception as e:
    print('Error: {e}')

def cleaning():
  baseDir = Path(__file__).parent.parent.parent
  dateNow = datetime.datetime.now()
  dateDir = dateNow.strftime("%Y%m%d")
  dateDirPath = os.path.join(baseDir, dateDir)
  if os.path.exists(dateDirPath):
    files = os.listdir(dateDirPath)
    print("\n".join(files))
    for fileName in files:
      filePath = os.path.join(dateDirPath, fileName)
      if os.path.isfile(filePath):
        os.remove(filePath)
    os.rmdir(dateDirPath)
  fileToRemove = os.path.join(baseDir, "jobs", "missing_squadrats", "inProcess")
  print("File to removed: " + fileToRemove)
  if os.path.exists(fileToRemove):
    os.remove(fileToRemove)
    print("inProcess removed")
  fileToRemove = os.path.join(baseDir, "jobs", "missing_squadrats", kmlFile)
  print("File to removed: " + fileToRemove)
  if os.path.exists(fileToRemove):
    os.remove(fileToRemove)
    print("kmlFile removed")
  fileToRemove = os.path.join(baseDir, "jobs", "missing_squadrats", kmlFile.replace(".kml", ".sh"))
  print("File to removed: " + fileToRemove)
  if os.path.exists(fileToRemove):
    os.remove(fileToRemove)
    print("shFile removed")
  fileToRemove = os.path.join(baseDir, "jobs", "missing_squadrats", kmlFile.replace(".kml", ".csv"))
  print("File to removed: " + fileToRemove)
  if os.path.exists(fileToRemove):
    os.remove(fileToRemove)
    print("csvFile removed")
  return

# Arguments

def fail(message):
  sys.exit("Invalid argument: " + message)

def parseCoordinate(value, name, limit):
  try:
    number = float(value)
  except ValueError:
    fail(name + " is not a number")
  if not math.isfinite(number) or not -limit <= number <= limit:
    fail(name + " must be between " + str(-limit) + " and " + str(limit))
  return number

arguments = sys.argv
print(arguments)
if len(arguments) != 10:
  sys.exit("Usage: python3 missing_squadrats.py kml-file userID NWlon NWlat SElon SElat lineWeight lineColor zoom")

# Values end up in file paths, file deletions and mkgmap input files, so
# only accept strictly formatted values.
kmlFile = arguments[1]
if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,200}\.kml", kmlFile):
  fail("kml-file must be a plain .kml file name inside the jobs directory")
userName = arguments[2]
if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", userName):
  fail("userID may only contain letters, digits, '_' and '-'")
NWlon = parseCoordinate(arguments[3], "NWlon", 180) # lon, ytile, col, index 1, ~25
NWlat = parseCoordinate(arguments[4], "NWlat", 85.05) # lat, xtile, row, index 0, ~60
SElon = parseCoordinate(arguments[5], "SElon", 180) # lon, ytile, col, index 1, ~25
SElat = parseCoordinate(arguments[6], "SElat", 85.05) # lat, xtile, row, index 0, ~60
if not (NWlon < SElon and NWlat > SElat):
  fail("NW corner must be north-west of the SE corner")
if not re.fullmatch(r"[0-9]{1,2}", arguments[7]) or not 1 <= int(arguments[7]) <= 10:
  fail("lineWeight must be an integer between 1 and 10")
lineWeight = str(int(arguments[7]))
if not re.fullmatch(r"[0-9A-Fa-f]{6}", arguments[8]):
  fail("lineColor must be a 6 digit hex color without '#'")
lineColor = "#" + arguments[8]
if arguments[9] not in ("14", "17"):
  fail("zoom must be 14 or 17")
zoom = int(arguments[9])

# Limit the map size so a single job cannot exhaust the server's memory
# (roughly 1.2 KB of Python memory per square, plus mkgmap).
maxSquares = 1500000
cornerNW = deg2num(NWlat, NWlon, zoom)
cornerSE = deg2num(SElat, SElon, zoom)
if (cornerSE[0] - cornerNW[0]) * (cornerSE[1] - cornerNW[1]) > maxSquares:
  fail("map area has more than " + str(maxSquares) + " squares")
# squadratinhosLineWidth = "4"
# squadratinhosColor = "#44a832"

# Variables

logFilePath = "/home/users/oranta/"
logFile = open(logFilePath + "missingSquadrats.log", "a")  # append mode
# zoom = 17
script_dir = os.path.dirname(__file__) + "/" #<-- absolute dir the script is in
missing_squadrats_dir = script_dir
kmlFilePath = missing_squadrats_dir + '../../jobs/missing_squadrats/' + kmlFile
# kmlFilePath = kmlFile
print('KML file: ', kmlFile, '<BR>\r\n')

tic = time.perf_counter()

# Main program

# Calculate squadrats grid corners
gridNW = deg2num(NWlat, NWlon, zoom)
gridSE = deg2num(SElat, SElon, zoom)
print('Grid corners: ', gridNW, ' and ', gridSE, ', dimensions: ', gridSE[1] - gridNW[1], ' and ', gridSE[0] - gridNW[0])

# Read a kml file and store the tile polygons
data = readKmlFile(kmlFilePath)

print('Time after bounding box test: ', time.perf_counter() - tic, ' seconds<BR>\r\n')

# Calculate square edges and centres for the map area
lonEdges, latEdges, lonCenters, latCenters = gridAxes(gridNW, gridSE, zoom)

# Flag the squares whose centre is inside a visited area
visited = markVisited(readPolygons(data), lonCenters, latCenters)
del data

print('Time before osm write: ', time.perf_counter() - tic, ' seconds<BR>\r\n')

# Create mkgmap mkgmap.style and typ.txt
writeMkgmapStyleTyp(lineWeight, lineColor, script_dir, zoom)

# Create an osm file with the outlines of the unvisited squares
print('Unvisited squares: ', visited.size - int(numpy.count_nonzero(visited)))
lineCount = writeGridLines(visited, lonEdges, latEdges, zoom, "newsquadrats.osm")
print('Grid lines: ', lineCount)

print('Time after osm write: ', time.perf_counter() - tic, ' seconds<BR>\r\n')
print('Number of tiles: ', (gridSE[1] - gridNW[1]) *  (gridSE[0] - gridNW[0]))

# Create an img file from the osm file
mapName = osm2img(2 * lineCount)

# Remove temporary files
# https://www.geeksforgeeks.org/delete-a-directory-or-file-using-python/
cleaning()

print('Total time: ', time.perf_counter() - tic, ' seconds<BR>\r\n')

timeNow = datetime.datetime.now()
timeStamp = timeNow.strftime("%d/%m/%Y %H:%M:%S")
timeTotal = time.perf_counter() - tic

# Write new mapName to the file
append_text_to_file(logFilePath + "mapName.txt", timeStamp + "," + str(zoom) + "," + str((gridSE[1] - gridNW[1]) * (gridSE[0] - gridNW[0])) + "," + str(mapName) + "\n")

logFile.write(timeStamp + ";" + userName + ";" + str(timeTotal) + "\n")

logFile.close()

'''
toLog = 'Kml file: ' + kmlFile
logFile.write(toLog + "\n")

toLog = 'Total time: ' + str(time.perf_counter() - tic) + ' seconds'
logFile.write(toLog + "\n---\n")

logFile.close()
'''

