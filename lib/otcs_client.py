"""
Self-contained REST client for OpenText Content Management (OTCS).

Configuration via environment variables:
  OTCS_BASE_URL   - e.g. https://otcs.example.com/otcs/cs.exe
  OTCS_USERNAME   - service account username
  OTCS_PASSWORD   - service account password

No hardcoded credentials, hostnames, or client-specific values.
"""

import json
import os
from typing import Any
from urllib.parse import urljoin

import requests


class OTCSClient:
    """Thin REST wrapper for the OpenText Content Management API."""

    def __init__(
        self,
        base_url: str | None = None,
        username: str | None = None,
        password: str | None = None,
    ) -> None:
        self.base_url = (base_url or os.environ["OTCS_BASE_URL"]).rstrip("/")
        self._username = username or os.environ["OTCS_USERNAME"]
        self._password = password or os.environ["OTCS_PASSWORD"]
        self._ticket: str | None = None
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})

    # ------------------------------------------------------------------
    # Auth
    # ------------------------------------------------------------------

    def authenticate(self) -> str:
        """Obtain an OTCSTicket and cache it on the session."""
        resp = self.session.post(
            f"{self.base_url}/api/v1/auth",
            data={"username": self._username, "password": self._password},
        )
        resp.raise_for_status()
        ticket = resp.json()["ticket"]
        self._ticket = ticket
        self.session.headers["OTCSTicket"] = ticket
        return ticket

    def _ensure_auth(self) -> None:
        if not self._ticket:
            self.authenticate()

    # ------------------------------------------------------------------
    # Node operations
    # ------------------------------------------------------------------

    def get_node(self, node_id: int, include_metadata: bool = False) -> dict:
        """Return node properties. Pass include_metadata=True to also fetch categories."""
        self._ensure_auth()
        url = f"{self.base_url}/api/v2/nodes/{node_id}"
        params: dict[str, Any] = {}
        if include_metadata:
            params["metadata"] = True
        resp = self.session.get(url, params=params)
        resp.raise_for_status()
        return resp.json()["results"]["data"]

    def create_node(
        self,
        parent_id: int,
        name: str,
        node_type: int = 0,
        description: str = "",
        extra: dict | None = None,
    ) -> dict:
        """
        Create a node under parent_id.

        node_type values:
          0  = Document
          1  = Shortcut
          2  = Container (Generic)
          136 = Folder
          144 = Document (alias)

        Uses the application/x-www-form-urlencoded + body JSON-string write contract.
        """
        self._ensure_auth()
        payload: dict[str, Any] = {
            "type": node_type,
            "parent_id": parent_id,
            "name": name,
        }
        if description:
            payload["description"] = description
        if extra:
            payload.update(extra)

        resp = self.session.post(
            f"{self.base_url}/api/v2/nodes",
            data={"body": json.dumps(payload)},
        )
        resp.raise_for_status()
        return resp.json()["results"]["data"]

    def update_node(self, node_id: int, fields: dict) -> dict:
        """
        Update node properties (name, description, etc.).

        Uses the PATCH + body JSON-string write contract.
        """
        self._ensure_auth()
        resp = self.session.patch(
            f"{self.base_url}/api/v2/nodes/{node_id}",
            data={"body": json.dumps(fields)},
        )
        resp.raise_for_status()
        return resp.json()["results"]["data"]

    def delete_node(self, node_id: int) -> None:
        """Permanently delete a node."""
        self._ensure_auth()
        resp = self.session.delete(f"{self.base_url}/api/v2/nodes/{node_id}")
        resp.raise_for_status()

    # ------------------------------------------------------------------
    # Document version upload
    # ------------------------------------------------------------------

    def upload_version(
        self,
        node_id: int,
        file_path: str,
        description: str = "",
    ) -> dict:
        """Add a new version to an existing document node."""
        self._ensure_auth()
        with open(file_path, "rb") as fh:
            resp = self.session.post(
                f"{self.base_url}/api/v2/nodes/{node_id}/versions",
                files={"file": fh},
                data={"description": description} if description else {},
            )
        resp.raise_for_status()
        return resp.json()["results"]["data"]

    # ------------------------------------------------------------------
    # Category / attribute operations
    # ------------------------------------------------------------------

    def set_category(self, node_id: int, category_id: int, attributes: dict) -> dict:
        """
        Apply (or replace) a category on a node.

        attributes keys follow the {category_id}_{attribute_id} pattern,
        e.g. {"12345_2": "Value", "12345_3": ["Multi", "Value"]}.

        Attribute IDs start at 2 (ID 1 is reserved for the category name).
        """
        self._ensure_auth()
        payload = {
            "category_id": category_id,
            "roles": {"categories": {str(category_id): attributes}},
        }
        resp = self.session.post(
            f"{self.base_url}/api/v2/nodes/{node_id}/categories",
            data={"body": json.dumps(payload)},
        )
        resp.raise_for_status()
        return resp.json()

    def update_category(self, node_id: int, category_id: int, attributes: dict) -> dict:
        """Partial-update attributes on an already-applied category."""
        self._ensure_auth()
        payload = {"roles": {"categories": {str(category_id): attributes}}}
        resp = self.session.put(
            f"{self.base_url}/api/v2/nodes/{node_id}/categories/{category_id}",
            data={"body": json.dumps(payload)},
        )
        resp.raise_for_status()
        return resp.json()

    def get_categories(self, node_id: int) -> list[dict]:
        """Return all categories applied to a node."""
        self._ensure_auth()
        resp = self.session.get(
            f"{self.base_url}/api/v2/nodes/{node_id}/categories"
        )
        resp.raise_for_status()
        return resp.json().get("results", [])

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    def search(
        self,
        query: str,
        limit: int = 25,
        offset: int = 0,
        where_clause: str = "",
        facets: list[str] | None = None,
    ) -> dict:
        """
        Execute a full-text or metadata search.

        query      - Livelink query syntax or free text
        where_clause - Optional OTSQL WHERE fragment for metadata filtering
        facets     - List of category attribute keys to facet on
        """
        self._ensure_auth()
        params: dict[str, Any] = {
            "where": query,
            "limit": limit,
            "page": (offset // limit) + 1,
        }
        if where_clause:
            params["where_facet"] = where_clause
        if facets:
            params["facets"] = ",".join(facets)

        resp = self.session.get(
            f"{self.base_url}/api/v2/search",
            params=params,
        )
        resp.raise_for_status()
        return resp.json()

    def search_all(self, query: str, page_size: int = 100, **kwargs) -> list[dict]:
        """Paginate through all search results and return a flat list of items."""
        self._ensure_auth()
        results: list[dict] = []
        offset = 0
        while True:
            page = self.search(query, limit=page_size, offset=offset, **kwargs)
            items = page.get("results", [])
            results.extend(items)
            total = page.get("collection", {}).get("paging", {}).get("total_count", 0)
            offset += page_size
            if offset >= total or not items:
                break
        return results

    # ------------------------------------------------------------------
    # ACL / Permissions
    # ------------------------------------------------------------------

    def get_acl(self, node_id: int) -> dict:
        """Return the ACL (access control list) for a node."""
        self._ensure_auth()
        resp = self.session.get(
            f"{self.base_url}/api/v2/nodes/{node_id}/permissions"
        )
        resp.raise_for_status()
        return resp.json()

    def set_permission(
        self,
        node_id: int,
        permission_type: str,
        entries: list[dict],
        apply_to_subitems: bool = False,
    ) -> dict:
        """
        Set permissions on a node.

        permission_type: 'public', 'owner', 'group', 'custom'
        entries: list of {"right_id": <user/group id>, "permissions": {...}}

        Permission flags: see, see_contents, modify, edit_attributes,
                          add_items, reserve, add_major_version, delete_versions,
                          delete, edit_permissions
        """
        self._ensure_auth()
        payload = {
            "permissions": entries,
            "apply_to": "self_and_sub" if apply_to_subitems else "self",
        }
        resp = self.session.put(
            f"{self.base_url}/api/v2/nodes/{node_id}/permissions/{permission_type}",
            data={"body": json.dumps(payload)},
        )
        resp.raise_for_status()
        return resp.json()

    # ------------------------------------------------------------------
    # Business Workspace
    # ------------------------------------------------------------------

    def get_business_workspace(self, ext_system_id: str, ext_object_id: str) -> dict | None:
        """Look up a Business Workspace by external system + object key. Returns None if not found."""
        self._ensure_auth()
        resp = self.session.get(
            f"{self.base_url}/api/v2/businessworkspaces",
            params={"ext_system_id": ext_system_id, "ext_object_id": ext_object_id},
        )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        results = resp.json().get("results", [])
        return results[0] if results else None

    def create_business_workspace(
        self,
        template_id: int,
        parent_id: int,
        name: str,
        ext_system_id: str,
        ext_object_id: str,
        ext_object_type: str,
    ) -> dict:
        """Create a Business Workspace from a template and link it to an external object."""
        self._ensure_auth()
        payload = {
            "template_id": template_id,
            "parent_id": parent_id,
            "name": name,
            "ext_system_id": ext_system_id,
            "ext_object_id": ext_object_id,
            "ext_object_type": ext_object_type,
        }
        resp = self.session.post(
            f"{self.base_url}/api/v2/businessworkspaces",
            data={"body": json.dumps(payload)},
        )
        resp.raise_for_status()
        return resp.json()["results"]["data"]
