import requests
from typing import Any, Dict, List, Optional

BASE = "https://datos.gob.cl"
CKAN_ACTION = f"{BASE}/api/3/action"

class CkanError(RuntimeError):
    pass

def _get(action: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Llama a la Action API de CKAN por GET y retorna result.
    """
    url = f"{CKAN_ACTION}/{action}"
    r = requests.get(url, params=params, timeout=40, headers={"User-Agent": "USS-SolemneII-DataViz/1.0"})
    r.raise_for_status()
    data = r.json()
    if not data.get("success", False):
        raise CkanError(f"CKAN error en {action}: {data}")
    return data["result"]

def package_search(query: str, rows: int = 10) -> Dict[str, Any]:
    return _get("package_search", {"q": query, "rows": rows})

def package_show(package_id: str) -> Dict[str, Any]:
    return _get("package_show", {"id": package_id})

def resource_show(resource_id: str) -> Dict[str, Any]:
    return _get("resource_show", {"id": resource_id})

def datastore_search(resource_id: str, limit: int = 5000, offset: int = 0) -> Dict[str, Any]:
    return _get("datastore_search", {"resource_id": resource_id, "limit": limit, "offset": offset})

def fetch_all_datastore(resource_id: str, page_size: int = 5000, max_pages: int = 20) -> List[Dict[str, Any]]:
    """
    Descarga registros desde DataStore paginando.
    Limita páginas para evitar cargas enormes.
    """
    records: List[Dict[str, Any]] = []
    offset = 0
    for _ in range(max_pages):
        res = datastore_search(resource_id, limit=page_size, offset=offset)
        batch = res.get("records", [])
        if not batch:
            break
        records.extend(batch)
        offset += page_size
        if len(batch) < page_size:
            break
    return records
