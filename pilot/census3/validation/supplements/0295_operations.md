# Unit 295 (Anytype) — tools generated from the Anytype OpenAPI spec
Source: npm @anyproto/anytype-mcp 1.0.7, scripts/openapi.json (the server converts each operation into one
tool; at run time it reads the spec from the local Anytype app).

- `create_api_key` — POST /v1/auth/api_keys — Create API Key
- `create_auth_challenge` — POST /v1/auth/challenges — Create Challenge
- `search_global` — POST /v1/search — Search objects across all spaces
- `list_spaces` — GET /v1/spaces — List spaces
- `create_space` — POST /v1/spaces — Create space
- `get_space` — GET /v1/spaces/{space_id} — Get space
- `update_space` — PATCH /v1/spaces/{space_id} — Update space
- `add_list_objects` — POST /v1/spaces/{space_id}/lists/{list_id}/objects — Add objects to list
- `remove_list_object` — DELETE /v1/spaces/{space_id}/lists/{list_id}/objects/{object_id} — Remove object from list
- `get_list_views` — GET /v1/spaces/{space_id}/lists/{list_id}/views — Get list views
- `get_list_objects` — GET /v1/spaces/{space_id}/lists/{list_id}/views/{view_id}/objects — Get objects in list
- `list_members` — GET /v1/spaces/{space_id}/members — List members
- `get_member` — GET /v1/spaces/{space_id}/members/{member_id} — Get member
- `list_objects` — GET /v1/spaces/{space_id}/objects — List objects
- `create_object` — POST /v1/spaces/{space_id}/objects — Create object
- `delete_object` — DELETE /v1/spaces/{space_id}/objects/{object_id} — Delete object
- `get_object` — GET /v1/spaces/{space_id}/objects/{object_id} — Get object
- `update_object` — PATCH /v1/spaces/{space_id}/objects/{object_id} — Update object
- `list_properties` — GET /v1/spaces/{space_id}/properties — List properties
- `create_property` — POST /v1/spaces/{space_id}/properties — Create property
- `delete_property` — DELETE /v1/spaces/{space_id}/properties/{property_id} — Delete property
- `get_property` — GET /v1/spaces/{space_id}/properties/{property_id} — Get property
- `update_property` — PATCH /v1/spaces/{space_id}/properties/{property_id} — Update property
- `list_tags` — GET /v1/spaces/{space_id}/properties/{property_id}/tags — List tags
- `create_tag` — POST /v1/spaces/{space_id}/properties/{property_id}/tags — Create tag
- `delete_tag` — DELETE /v1/spaces/{space_id}/properties/{property_id}/tags/{tag_id} — Delete tag
- `get_tag` — GET /v1/spaces/{space_id}/properties/{property_id}/tags/{tag_id} — Get tag
- `update_tag` — PATCH /v1/spaces/{space_id}/properties/{property_id}/tags/{tag_id} — Update tag
- `search_space` — POST /v1/spaces/{space_id}/search — Search objects within a space
- `list_types` — GET /v1/spaces/{space_id}/types — List types
- `create_type` — POST /v1/spaces/{space_id}/types — Create type
- `delete_type` — DELETE /v1/spaces/{space_id}/types/{type_id} — Delete type
- `get_type` — GET /v1/spaces/{space_id}/types/{type_id} — Get type
- `update_type` — PATCH /v1/spaces/{space_id}/types/{type_id} — Update type
- `list_templates` — GET /v1/spaces/{space_id}/types/{type_id}/templates — List templates
- `get_template` — GET /v1/spaces/{space_id}/types/{type_id}/templates/{template_id} — Get template
