import json,urllib.request,urllib.parse
UA={'User-Agent':'museum-picks (personal, github.com/sarah-buxton/vintage-digest)'}
def get(u,n=1500):
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=40)
        return r.status,r.headers.get('content-type'),r.read(400000).decode('utf8','replace')[:n]
    except Exception as e: return 'ERR',type(e).__name__,str(e)[:200]
T={
'met_search':'https://collectionapi.metmuseum.org/public/collection/v1/search?departmentId=9&hasImages=true&q=nude',
'met_obj':'https://collectionapi.metmuseum.org/public/collection/v1/objects/372942',
'aic':'https://api.artic.edu/api/v1/artworks/search?q=nude&query[term][is_public_domain]=true&fields=id,title,artist_title,dimensions_detail,image_id,thumbnail,artwork_type_title&limit=2',
'cma':'https://openaccess-api.clevelandart.org/api/artworks/?q=nude&type=Drawing&cc0=1&has_image=1&limit=1&fields=id,accession_number,title,creators,dimensions,images,url,technique',
'smk':'https://api.smk.dk/api/v1/art/search/?keys=nude&filters=%5Bpublic_domain:true%5D,%5Bhas_image:true%5D&offset=0&rows=1',
'rijks_search':'https://data.rijksmuseum.nl/search/collection?creator=Samuel%20Jessurun%20de%20Mesquita&imageAvailable=true',
'rijks_obj':'https://data.rijksmuseum.nl/200371423',
'nga_img':'https://raw.githubusercontent.com/NationalGalleryOfArt/opendata/main/data/published_images.csv',
'nga_dim':'https://raw.githubusercontent.com/NationalGalleryOfArt/opendata/main/data/objects_dimensions.csv',
'nga_obj':'https://raw.githubusercontent.com/NationalGalleryOfArt/opendata/main/data/objects.csv',
'natmus':'https://api.nationalmuseum.se/api/objects?limit=1',
'si':'https://api.si.edu/openaccess/api/v1.0/search?q=unit_code:FSG+AND+ink&rows=1&api_key=DEMO_KEY',
'staedel':'https://sammlung.staedelmuseum.de/en/search?q=nude',
'mia':'https://search.artsmia.org/nude?size=1',
'yale':'https://lux.collections.yale.edu/api/search/item?q=%7B%22text%22%3A%22nude%22%7D',
}
for k,u in T.items():
    s,c,b=get(u); print('=====',k,s,c); print(b)
