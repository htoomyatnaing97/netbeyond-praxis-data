"""Generate a Germany-wide open practice directory from a filtered Geofabrik extract."""
import datetime
import hashlib
import json
import pathlib
import sys
import tempfile
from osgeo import gdal

gdal.UseExceptions()
fields = 'name,operator,amenity,healthcare,addr:city,addr:street,addr:housenumber,addr:postcode,healthcare:speciality,phone,contact:phone,website,contact:website,opening_hours'
layers = ['points','lines','multipolygons','multilinestrings','other_relations']

def records(path):
    with tempfile.NamedTemporaryFile(mode='w', suffix='.ini') as config:
        config.write('closed_ways_are_polygons=amenity,healthcare,building\n')
        for layer in layers:
            config.write(f'[{layer}]\nosm_id=yes\nattributes={fields}\nother_tags=no\n')
        config.flush()
        ds = gdal.OpenEx(path, gdal.OF_VECTOR, open_options=['CONFIG_FILE='+config.name])
        for i in range(ds.GetLayerCount()):
            ds.GetLayerByIndex(i).SetAttributeFilter("amenity = 'doctors' OR healthcare = 'doctor'")
        while True:
            feature, layer = ds.GetNextFeature()[:2]
            if feature is None:
                break
            def tag(key):
                return feature.GetField(key.replace(':','_')) or ''
            osmtype = {'points':'node','lines':'way'}.get(layer.GetName(),'relation')
            ident = tag('osm_id')
            if layer.GetName() == 'multipolygons' and not ident:
                osmtype, ident = 'way', tag('osm_way_id')
            geom = feature.GetGeometryRef()
            if not geom or geom.IsEmpty() or not ident:
                continue
            pt = geom.Centroid()
            row = dict(osm=f'{osmtype}/{ident}', name=tag('name') or tag('operator'),
                       street=tag('addr:street'), number=tag('addr:housenumber'), city=tag('addr:city'),
                       postcode=tag('addr:postcode'), specialty=tag('healthcare:speciality'),
                       phone=tag('contact:phone') or tag('phone'), website=tag('contact:website') or tag('website'),
                       hours=tag('opening_hours'), lat=round(pt.GetY(),6), lon=round(pt.GetX(),6))
            yield {k:v for k,v in row.items() if v != ''}

if __name__ == '__main__':
    source, timestamp, output = sys.argv[1:]
    out = pathlib.Path(output)
    out.mkdir(exist_ok=True,parents=True)
    date = datetime.datetime.fromisoformat(timestamp.replace('Z','+00:00')).date().isoformat()
    rows = sorted(records(source),key=lambda r:(not r.get('name'),r.get('name','').casefold(),r['osm']))
    manifest = out/'germany-manifest.json'
    floor = .75 * json.loads(manifest.read_text())['count'] if manifest.exists() else 10000
    if len(rows)<floor or len({r['osm'] for r in rows}) != len(rows):
        raise ValueError('Incomplete extract or duplicate object IDs')
    data = dict(scope='DE',date=date,license='ODbL-1.0',attribution='© OpenStreetMap contributors',rows=rows)
    content = json.dumps(data,ensure_ascii=False,separators=(',',':')).encode()
    (out/'germany.json').write_bytes(content)
    manifest.write_text(json.dumps(dict(scope='DE',date=date,count=len(rows),sha256=hashlib.sha256(content).hexdigest())))
