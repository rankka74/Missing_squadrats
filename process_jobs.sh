#!/bin/bash
# Processes all pending map jobs once, then exits. Run it from cron.
#
# A job is <name>.csv (written by web-gui/upload.php) plus <name>.kml in the
# jobs directory. On success missing_squadrats.py deletes both files; failed
# jobs are moved to the jobs/failed/ directory so they are not retried forever.
#
# The defaults assume this file sits next to missing_squadrats.py in the
# directory layout described in INSTALL.md. Edit them here if yours differs.
DIR=$(cd "$(dirname "$0")" && pwd)
PYTHON=${PYTHON:-python3}
SCRIPT=${SCRIPT:-$DIR/missing_squadrats.py}
JOBS=${JOBS:-$DIR/../../jobs/missing_squadrats}

# missing_squadrats.py writes its working osm file to the current directory.
cd "$DIR" || exit 1

# Jobs share working files, so only one may run at a time. If a previous run
# is still busy (e.g. a big map), this run exits and cron tries again later.
exec 9>"$JOBS/.lock"
flock -n 9 || exit 0

shopt -s nullglob
for csv in "$JOBS"/*.csv; do
  # filename,username,nwlon,nwlat,selon,selat,lineWeight,lineColor,zoomLevel
  IFS=, read -r filename username nwlon nwlat selon selat weight color zoom < "$csv"
  if [ ! -f "$JOBS/$filename.kml" ]; then
    echo "Skipping $csv: $filename.kml not found"
    continue
  fi
  echo "$(date '+%F %T') Processing $filename"
  if ! "$PYTHON" "$SCRIPT" "$filename.kml" "$username" "$nwlon" "$nwlat" "$selon" "$selat" "$weight" "$color" "$zoom"; then
    echo "$(date '+%F %T') Job $filename failed, moving it to $JOBS/failed/"
    mkdir -p "$JOBS/failed"
    mv -f "$csv" "$JOBS/$filename.kml" "$JOBS/failed/" 2>/dev/null
  fi
done
