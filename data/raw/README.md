# Raw Local Data (Gitignored)

Store locally downloaded large datasets here during local development and M0–M3 validation:

- OpenStreetMap extracts covering Shenzhen and required boundary margins (`*.osm.pbf`)
- Copernicus DEM GLO-30 tiles (`*.tif` / `*.geotiff`) covering Shenzhen

Do **not** commit raw geospatial datasets or unredacted personal GPS traces into Git.
Record dataset sources, versions, download dates, and license/attribution details in `docs/evidence/research-tracker.md`.
