"""Build the Berlin open directory from a Geofabrik OSM extract."""
import datetime
import json
import pathlib
import sys
import tempfile
from osgeo import gdal

gdal.UseExceptions()
keys = ['name','amenity','healthcare','addr:street','addr:housenumber','addr:postcode',
        'healthcare:speciality','phone','contact:phone','website','contact:website',
        'opening_hours','language:my','language:en']
sections = ['points','lines','multipolygons','multilinestrings','other_relations']
config = 'closed_ways_are_polygons=amenity,healthcare,building\n'
for layer in sections:
    config += f'[{layer}]\nosm_id=yes\nattributes={",".join(keys)}\nother_tags=no\n'

def extract(source):
    rows = []
    with tempfile.NamedTemporaryFile(mode='w', suffix='.ini') as tmp:
        tmp.write(config)
        tmp.flush()
        ds = gdal.OpenEx(source, gdal.OF_VECTOR, open_options=['CONFIG_FILE='+tmp.name])
        for i in range(ds.GetLayerCount()):
            layer = ds.GetLayerByIndex(i)
            layer.SetAttributeFilter("amenity = 'doctors' OR healthcare = 'doctor'")
        while True:
            feature, layer = ds.GetNextFeature()
            if feature is None:
                break
            def tag(key):
                return feature.GetField(key.replace(':','_')) or ''
            typ = {'points':'node','lines':'way'}.get(layer.GetName(),'relation')
            oid = tag('osm_id')
            if layer.GetName()=='multipolygons' and not oid:
                typ, oid = 'way', tag('osm_way_id')
            point = feature.GetGeometryRef().Centroid()
            rows.append(dict(osm=f'{typ}/{oid}', name=tag('name'), street=tag('addr:street'),
                number=tag('addr:housenumber'), postcode=tag('addr:postcode'),
                specialty=tag('healthcare:speciality'), phone=tag('contact:phone') or tag('phone'),
                website=tag('contact:website') or tag('website'), hours=tag('opening_hours'),
                language_my=tag('language:my'),language_en=tag('language:en'),
                lat=round(point.GetY(),6), lon=round(point.GetX(),6)))
    if not rows or len(set(r['osm'] for r in rows)) != len(rows):
        raise ValueError('Missing or duplicate map records')
    return sorted(rows, key=lambda row:row['name'].casefold())

if __name__ == '__main__':
    rows = extract(sys.argv[1])
    target = pathlib.Path(sys.argv[3])
    if target.exists() and len(rows) < 0.75 * len(json.loads(target.read_text())['rows']):
        raise ValueError('Unexpected drop in record count')
    date = datetime.datetime.fromisoformat(sys.argv[2].replace('Z','+00:00')).date().isoformat()
    target.write_text(json.dumps(dict(date=date, rows=rows),ensure_ascii=False,separators=(',',':')))
