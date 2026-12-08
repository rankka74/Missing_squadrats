# 0,5k 1.4s python3 missing_squadrats.py squadrats-2026-02-01.kml Olli 24.859027260564833 60.220602974148186 24.947346246430854 60.197660629350736
# 5k 1.3s python3 missing_squadrats.py squadrats-2026-02-01.kml Olli 24.770523773101576 60.24742687505427 25.038256873130614 60.17788619144401
# 50k 2.5s python3 missing_squadrats.py squadrats-2026-02-01.kml Olli 24.52973612516265 60.310623797012106 25.341351115397025 60.099768666739884
# 350k 14s python3 missing_squadrats.py squadrats-2026-02-01.kml Olli 23.915899293552584 60.620612278297 26.103576753669447 60.02911120290123
# 1050k 14s python3 missing_squadrats.py squadrats-2026-02-01.kml Olli 23.18334864383624 60.89758612807452 26.992316334266196 59.869643254202145
# 2101k 14s python3 missing_squadrats.py squadrats-2026-02-01.kml Olli 22.392745132218305 61.10414236956497 27.779438898665266 59.6502656664513
# ./python3/venv/bin/python3 sites/oranta.kapsi.fi/src/missing_squadrats/beta/missing_squadrats.py 2026-08-02-Olli-corr.kml Olli-corr 24.597015380859 60.303144396155 25.241775512695 60.123039487457 4 000000 17 corridor

import sys
import os
import time
import math
from shapely.geometry import Point, Polygon, LineString, MultiLineString, MultiPoint, mapping, box
from shapely.ops import transform
from pyproj import Transformer
import datetime
from pathlib import Path
import shutil
import subprocess
import gpxpy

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

def tile_center(x, y, z):
  lat1, lon1 = num2deg(x, y, z)
  lat2, lon2 = num2deg(x + 1, y + 1, z)
  return (
    (lon1 + lon2) / 2,
    (lat1 + lat2) / 2
  )

def readKmlFile(kmlFilePath):
  with open(kmlFilePath) as f:
    data = f.read()
    if zoom == 17:
      data = data.split("<name>squadratinhos</name>")[1].split("<name>ubersquadrat</name>")[0].splitlines()
    elif zoom == 14:
      data = data.split("<name>squadrats</name>")[1].split("<name>squadratinhos</name>")[0].splitlines()
  return data

def createGridPoints(gridNW, gridSE, zoom):
  gridPoints = []
  for x in range(gridNW[0], gridSE[0], 1): # lat, xtile, row, index 0, ~60
    for y in range(gridNW[1], gridSE[1], 1): # lon, ytile, col, index 1, ~25
      lat, lon = num2deg(x + 0.5, y - 0.5, zoom)
      gridPoints.append((lat, lon))
  gridPoints = MultiPoint(gridPoints)
  return gridPoints

def processGrid(data, gridPoints, zoom):
  crossing = 0
  data = data[0].split("<MultiGeometry>")[1].split("</MultiGeometry>")[0] # Crop the data
  polygonList = data.split("</Polygon><Polygon>") # Split data into polygons
  NWlat = gridPoints.bounds[0]
  SElon = gridPoints.bounds[1]
  SElat = gridPoints.bounds[2]
  NWlon = gridPoints.bounds[3]
  print('SElat: ', SElat, ' SElon: ', SElon)
  for x in polygonList:
    boundaryCoords = []
    interior = []
    exterior = []
    outerBoundaryIsList = x.split("<outerBoundaryIs>") # Split polygon into outer boundaries (exteriors)
    for y in outerBoundaryIsList[1:]:
      y = y.split("<coordinates>")[1].split("</coordinates>")[0] # Crop the outer boundary 
      wayLength = y.count(" ") + 1
      y = y.replace(" ",",").split(",")
# https://www.kubeblogs.com/how-to-process-kml-files-with-pythons-shapely-library-for-detecting-geo-boundaries/
      for z in range(wayLength): # Iterate the coordinates
        lat_deg = float(y[z*2+1])
        lon_deg = float(y[z*2])
        boundaryCoords.append((lat_deg, lon_deg))
        if SElat < lat_deg:
          if NWlat > lat_deg:
            if NWlon < lon_deg:
              if SElon > lon_deg:
                crossing = 1
    exterior = boundaryCoords
    innerBoundaryIsList = x.split("<innerBoundaryIs>")
    for y in innerBoundaryIsList[1:]:
      boundaryCoords = []
      y = y.split("<coordinates>")[1].split("</coordinates>")[0]
      wayLength = y.count(" ") + 1
      y = y.replace(" ",",").split(",")
      for z in range(wayLength):
        lat_deg = float(y[z*2+1])
        lon_deg = float(y[z*2])
        boundaryCoords.append((lat_deg, lon_deg))
        if SElat < lat_deg:
          if NWlat > lat_deg:
            if NWlon < lon_deg:
              if SElon > lon_deg:
                crossing = 1
      interior.append(boundaryCoords)
    if crossing == 1:
      gridPoints = gridPoints - Polygon(exterior, holes = interior)
      crossing = 0
  crossing = 0
  return gridPoints

def corridor(zoom, gpxFilePath, corridorBuffer):
  # Read GPX
  with open(gpxFilePath, "r", encoding="utf-8") as f:
    gpx = gpxpy.parse(f)

  # Collect all track points
  coords = []

  for track in gpx.tracks:
    for segment in track.segments:
      for point in segment.points:
        coords.append((point.longitude, point.latitude))

  # Create LineString in WGS84
  line_wgs84 = LineString(coords)

  # Determine suitable UTM zone
  lon, lat = coords[0]

  utm_zone = int((lon + 180) / 6) + 1

  if lat >= 0:
    epsg = 32600 + utm_zone   # Northern hemisphere
  else:
    epsg = 32700 + utm_zone   # Southern hemisphere

  print("Using EPSG:", epsg)

  # Transform WGS84 -> UTM
  to_utm = Transformer.from_crs(
    "EPSG:4326",
    f"EPSG:{epsg}",
    always_xy=True
  )

  line_utm = transform(to_utm.transform, line_wgs84)

  # Create buffer
  corridor_utm = line_utm.buffer(corridorBuffer)

  # Transform back to WGS84
  to_wgs84 = Transformer.from_crs(
    f"EPSG:{epsg}",
    "EPSG:4326",
    always_xy=True
  )

  corridor_wgs84 = transform(to_wgs84.transform, corridor_utm)

  tiles = []
  tilesToTest = []
  lon, lat = coords[0]
  tilesToTest.append((deg2num(lat, lon, zoom)))

  i = 1
  numberOfTiles = 0
  while i == 1:
    x, y = tilesToTest[0]
    tiles.append(num2deg(x, y, zoom))
    if corridor_wgs84.contains(Point(tile_center(x-1, y, zoom))):
      if not (num2deg(x-1, y, zoom)) in tiles[-100:]:
        if not (x-1, y) in tilesToTest:
          tilesToTest.append((x-1, y))
    if corridor_wgs84.contains(Point(tile_center(x+1, y, zoom))):
      if not (num2deg(x+1, y, zoom)) in tiles[-100:]:
        if not (x+1, y) in tilesToTest:
          tilesToTest.append((x+1, y))
    if corridor_wgs84.contains(Point(tile_center(x, y+1, zoom))):
      if not (num2deg(x, y+1, zoom)) in tiles[-100:]:
        if not (x, y+1) in tilesToTest:
          tilesToTest.append((x, y+1))
    if corridor_wgs84.contains(Point(tile_center(x, y-1, zoom))):
      if not (num2deg(x, y-1, zoom)) in tiles[-100:]:
        if not (x, y-1) in tilesToTest:
          tilesToTest.append((x, y-1))
    del tilesToTest[0]
    print(len(tilesToTest))
    if len(tilesToTest) == 0:
      i = 0
    # numberOfTiles += 1
  print(MultiPoint(tiles))
  return MultiPoint(tiles)

def points2lines(tilePoints, nodeID, wayID):
  for x in tilePoints.geoms:
    lat_deg = x.xy[0][0] # lat, xtile, row, index 0, ~60
    lon_deg = x.xy[1][0] # lon, ytile, col, index 1, ~25
    xtile, ytile = deg2num(lat_deg, lon_deg, zoom)
    tileCoordinatesNW = num2deg(xtile, ytile, zoom)
    tileCoordinatesSE = num2deg(xtile + 1, ytile + 1, zoom)
    nodes.append((nodeID, tileCoordinatesNW[0], tileCoordinatesNW[1]))
    nodeID -= 1
    nodes.append((nodeID, tileCoordinatesSE[0], tileCoordinatesNW[1]))
    nodeID -= 1
    nodes.append((nodeID, tileCoordinatesSE[0], tileCoordinatesSE[1]))
    nodeID -= 1
    nodes.append((nodeID, tileCoordinatesNW[0], tileCoordinatesSE[1]))
    nodeID -= 1
    ways.append((wayID, nodeID + 4, nodeID + 3, nodeID + 2, nodeID + 1, nodeID + 4))
    wayID -= 1
  nodes.sort(reverse=False)
  return nodes, ways

def shapely2osm(nodes, ways, zoom):
  with open("newsquadrats.osm", "w") as f:
    f.write("<?xml version='1.0' encoding='UTF-8'?>\n")
    f.write("<osm version='0.6' upload='false' generator='JOSM'>\n")
    for x in nodes:
      f.write("  <node id='" + str(x[0]) + "' lat='" + str(x[1]) + "' lon='" + str(x[2]) + "' />\n")
    for x in ways:
      f.write("  <way id='" + str(x[0]) + "'>\n")
      for y in x[1:]:
        f.write("    <nd ref='" + str(y) + "' />\n")
      if zoom == 14:
        f.write("    <tag k='type' v='squadrats' />\n  </way>\n")
      elif zoom == 17:
        f.write("    <tag k='type' v='squadratinhos' />\n  </way>\n")
    f.write("</osm>\n")
  return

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

def osm2img():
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
  mkgmap_input = "--input-file=" + str(abs_osmfile_path)

  print(["java", "-ea", "-jar", abs_mkgmapfile_path, "--transparent", "--gmapsupp", mkgmap_family_id, mkgmap_mapname, mkgmap_overview_mapnumber, mkgmap_style_path, mkgmap_description, mkgmap_input, mkgmap_output_path, mkgmap_typ_path])
# subprocess.run(["java", "-ea", "-jar", abs_mkgmapfile_path, mkgmap_config_path, mkgmap_family_id, mkgmap_mapname, mkgmap_overview_mapnumber, mkgmap_style_path, mkgmap_typ_path, mkgmap_description, mkgmap_input, mkgmap_inputgrid, mkgmap_output_path])
  subprocess.run(["java", "-ea", "-jar", abs_mkgmapfile_path, "--transparent", "--gmapsupp", mkgmap_family_id, mkgmap_mapname, mkgmap_overview_mapnumber, mkgmap_style_path, mkgmap_description, mkgmap_input, mkgmap_output_path, mkgmap_typ_path])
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
  """
  if os.path.exists(dateDirPath):
    files = os.listdir(dateDirPath)
    print("\n".join(files))
    for fileName in files:
      filePath = os.path.join(dateDirPath, fileName)
      if os.path.isfile(filePath):
        os.remove(filePath)
    os.rmdir(dateDirPath)
  """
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

arguments = sys.argv
print(arguments)
kmlFile = arguments[1]
userName = arguments[2]
NWlon = float(arguments[3]) # lon, ytile, col, index 1, ~25
NWlat = float(arguments[4]) # lat, xtile, row, index 0, ~60
SElon = float(arguments[5]) # lon, ytile, col, index 1, ~25
SElat = float(arguments[6]) # lat, xtile, row, index 0, ~60
lineWeight = arguments[7]
lineColor = "#" + arguments[8]
zoom = float(arguments[9])
tileArea = arguments[10]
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
print('tileArea variable: ', tileArea, '<BR>\r\n')
print('KML file: ', kmlFile, '<BR>\r\n')
if tileArea == 'corridor':
  gpxFile = kmlFile.replace(".kml", ".gpx")
  gpxFilePath = missing_squadrats_dir + '../../jobs/missing_squadrats/' + gpxFile
  print('GPX file: ', gpxFilePath, '<BR>\r\n')

nodes = []
ways = []
boundaries = []
interior = []
nodeID = -4306537
wayID = -807654

tic = time.perf_counter()

# Main program

# Calculate squadrats grid corners
gridNW = deg2num(NWlat, NWlon, zoom)
gridSE = deg2num(SElat, SElon, zoom)
print('Grid corners: ', gridNW, ' and ', gridSE, ', dimensions: ', gridSE[1] - gridNW[1], ' and ', gridSE[0] - gridNW[0])

# Read a kml file and store the tile polygons
data = readKmlFile(kmlFilePath)

print('Time after bounding box test: ', time.perf_counter() - tic, ' seconds<BR>\r\n')

if tileArea == 'maparea':
  # Create a grid of tile centerpoints for the map area
  gridPoints = createGridPoints(gridNW, gridSE, zoom)

  print('Time after grid creation: ', time.perf_counter() - tic, ' seconds<BR>\r\n')

elif tileArea == 'corridor':
  if zoom == 14:
    corridorBuffer = 4000
  elif zoom == 17:
    corridorBuffer = 500
  gridPoints = corridor(zoom, gpxFilePath, corridorBuffer)

# Remove visited tile centerpoints
tilePoints = processGrid(data, gridPoints, zoom)

# Create a list of nodes and ways from the unvisited tile centerpoints
nodes, ways = points2lines(tilePoints, nodeID, wayID)

print('Time before osm write: ', time.perf_counter() - tic, ' seconds<BR>\r\n')

# Create mkgmap mkgmap.style and typ.txt
writeMkgmapStyleTyp(lineWeight, lineColor, script_dir, zoom)

# Create an osm file
shapely2osm(nodes, ways, zoom)

print('Time after osm write: ', time.perf_counter() - tic, ' seconds<BR>\r\n')
print('Number of tiles: ', (gridSE[1] - gridNW[1]) *  (gridSE[0] - gridNW[0]))

# Create an img file from the osm file
mapName = osm2img()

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

