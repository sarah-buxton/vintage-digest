import json,io,urllib.request,urllib.parse,subprocess,sys
subprocess.run([sys.executable,'-m','pip','-q','install','pillow'])
from PIL import Image
Image.MAX_IMAGE_PIXELS=None
UA={'User-Agent':'museum-picks (personal, github.com/sarah-buxton/vintage-digest)'}
def raw(u,h={}):
    r=urllib.request.urlopen(urllib.request.Request(u,headers={**UA,**h}),timeout=90); return r.read()
def dim(n,u):
    try:
        b=raw(u); im=Image.open(io.BytesIO(b)); print('DIM',n,im.size,im.format,len(b)//1024,'KB',u[:140])
    except Exception as e: print('DIM',n,'ERR',str(e)[:150],u[:140])
def js(n,u,k=6000):
    try: print('=====',n); print(json.dumps(json.loads(raw(u)))[:k])
    except Exception as e: print(n,'ERR',str(e)[:200])
aid='fa74552f-53c3-28bd-dc81-5c2f2b8143a1'
for s in ['843,','1686,','3000,','max','full']: dim('aic '+s,f'https://www.artic.edu/iiif/2/{aid}/full/{s}/0/default.jpg')
n='https://api.nga.gov/iiif/00007f61-4922-417b-8f27-893ea328206c'
for s in ['!700,700','max','full']: dim('nga '+s,f'{n}/full/{s}/0/default.jpg')
dim('met','https://images.metmuseum.org/CRDImages/dp/original/DT8269.jpg')
dim('cma print','https://openaccess-cdn.clevelandart.org/1998.6/1998.6_print.jpg')
for i in ('001','002','003','008'): dim('phillips '+i,f'https://dist.phillips.com/auction-assets/UK090120/9_{i}.jpg')
o=json.loads(raw('https://data.rijksmuseum.nl/200371423'))
print('RIJKS OBJ',json.dumps(o)[:9000])
try:
    v=o['shows'][0]['id'].replace('id.rijks','data.rijks'); vj=json.loads(raw(v)); print('VIS',json.dumps(vj)[:1500])
    d=vj['digitally_shown_by'][0]['id'].replace('id.rijks','data.rijks'); dj=json.loads(raw(d)); print('DIG',json.dumps(dj)[:1500])
    a=dj['access_point'][0]['id']; dim('rijks',a)
except Exception as e: print('RIJKS ERR',e)
s=json.loads(raw('https://api.smk.dk/api/v1/art/search/?keys=nude&filters=%5Bpublic_domain:true%5D,%5Bhas_image:true%5D&offset=0&rows=2'))
for it in s['items']: print('SMK',json.dumps({k:it.get(k) for k in('object_number','titles','image_native','image_iiif_id','image_thumbnail','image_width','image_height','techniques','production','frontend_url','image_mime_type')})[:1500]); dim('smk',it['image_native'])
for u in ['https://collectionapi.metmuseum.org/public/collection/v2/search?q=nude&hasImages=true','https://collectionapi.metmuseum.org/public/collection/v1/search?q=nude','https://api.si.edu/openaccess/api/v1.0/search?q=ink+AND+unit_code:FSG&rows=1&api_key=DEMO_KEY','https://api.si.edu/openaccess/api/v1.0/search?q=Goyo+woman&rows=1&api_key=DEMO_KEY','https://search.artsmia.org/nude%20drawing?size=1']: js(u,u,2500)
