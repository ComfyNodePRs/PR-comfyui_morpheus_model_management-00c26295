"""
Morpheus Model Management Node - Native ComfyUI Gallery Implementation
A ComfyUI custom node for browsing and selecting talent models with gallery interface
"""

import os
import json
import uuid
from PIL import Image
import torch
import numpy as np
from typing import Dict, List, Any, Tuple, Optional
# Conditional imports for ComfyUI environment
try:
    import server
    from aiohttp import web
    COMFYUI_AVAILABLE = True
except ImportError:
    # Mock objects for development environment
    server = None
    web = None
    COMFYUI_AVAILABLE = False

from .schema import CatalogManager, create_sample_catalog

# Node directory for file paths
NODE_DIR = os.path.dirname(os.path.abspath(__file__))
UI_STATE_FILE = os.path.join(NODE_DIR, "morpheus_ui_state.json")

# Helper functions for JSON state management
def load_json_file(file_path, default_data={}):
    if not os.path.exists(file_path):
        return default_data
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
            if not content:
                return default_data
            return json.loads(content)
    except Exception as e:
        print(f"Morpheus: Error loading {file_path}: {e}")
        return default_data

def save_json_file(data, file_path):
    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"Morpheus: Error saving {file_path}: {e}")

load_ui_state = lambda: load_json_file(UI_STATE_FILE)
save_ui_state = lambda data: save_json_file(data, UI_STATE_FILE)

# Safe route registration function
def register_routes():
    """Register API endpoints only when ComfyUI server is available"""
    if not COMFYUI_AVAILABLE or not server:
        return
    
    @server.PromptServer.instance.routes.get("/morpheus/talents")
    async def get_talents_endpoint(request):
        try:
            # Get query parameters
            filter_name = request.query.get('name', '').strip().lower()
            filter_tags_str = request.query.get('tags', '').strip().lower()
            filter_tags = [tag.strip() for tag in filter_tags_str.split(',') if tag.strip()]
            filter_logic = request.query.get('logic', 'OR').upper()
            filter_gender = request.query.get('gender', '').strip()
            filter_age_group = request.query.get('age_group', '').strip()
            filter_ethnicity = request.query.get('ethnicity', '').strip()
            filter_favorites_only = request.query.get('favorites_only', '').lower() == 'true'
            
            page = int(request.query.get('page', 1))
            page_size = int(request.query.get('page_size', 20))
            
            catalog_path = request.query.get('catalog_path', '')
            images_folder = request.query.get('images_folder', '')
            
            if not catalog_path or not images_folder:
                return web.json_response({"error": "Missing catalog_path or images_folder"}, status=400)
            
            # Resolve paths relative to node directory
            if not os.path.isabs(catalog_path):
                catalog_path = os.path.join(NODE_DIR, catalog_path)
            if not os.path.isabs(images_folder):
                images_folder = os.path.join(NODE_DIR, images_folder)
            
            # Initialize catalog manager
            manager = CatalogManager(catalog_path)
            catalog_data = manager.load_catalog()
            
            if not catalog_data:
                # Try to create sample catalog
                catalog_data = create_sample_catalog()
                try:
                    manager.save_catalog(catalog_data)
                except:
                    pass  # Continue even if can't save
            
            # Apply filters
            filters = {
                "name_filter": filter_name,
                "tag_filter": filter_tags,
                "tag_logic": filter_logic,
                "gender": filter_gender if filter_gender else None,
                "age_group": filter_age_group if filter_age_group else None,
                "ethnicity": filter_ethnicity if filter_ethnicity else None,
                "favorites_only": filter_favorites_only,
            }
            
            filtered_talents = manager.filter_talents(catalog_data.get("talents", []), filters)
            
            # Add thumbnail and full image URLs to talents
            for talent in filtered_talents:
                talent_id = talent.get('id', '')
                if talent_id:
                    talent['thumbnail_url'] = f"/morpheus/thumbnail/{talent_id}?catalog_path={catalog_path}&images_folder={images_folder}"
                    talent['full_image_url'] = f"/morpheus/image/{talent_id}?catalog_path={catalog_path}&images_folder={images_folder}"
            
            # Pagination with special handling for page 1 (upload card + 7 talents)
            total_talents = len(filtered_talents)
            
            # Calculate total pages: page 1 has 7 talents + upload card, others have 8 talents
            if total_talents <= 7:
                total_pages = 1
            else:
                # Page 1: 7 talents, remaining pages: 8 talents each
                remaining_talents = total_talents - 7
                additional_pages = (remaining_talents + page_size - 1) // page_size
                total_pages = 1 + additional_pages
            
            # Calculate start and end indices
            if page == 1:
                # Page 1: show first 7 talents (upload card will be added client-side)
                start_index = 0
                end_index = min(7, total_talents)
            else:
                # Page N (N>1): show 8 talents starting from index 7 + (N-2)*8
                start_index = 7 + (page - 2) * page_size
                end_index = min(start_index + page_size, total_talents)
                
            paginated_talents = filtered_talents[start_index:end_index]
            
            return web.json_response({
                "talents": paginated_talents,
                "total_pages": total_pages,
                "current_page": page,
                "total_count": total_talents
            })
            
        except Exception as e:
            import traceback
            print(f"Morpheus: Error in get_talents_endpoint: {traceback.format_exc()}")
            return web.json_response({"error": str(e)}, status=500)

    @server.PromptServer.instance.routes.get("/morpheus/thumbnail/{talent_id}")
    async def get_thumbnail(request):
        talent_id = request.match_info.get('talent_id')
        
        # Enhanced path security validation
        if not talent_id:
            return web.Response(status=400)
        
        # Normalize and validate talent_id to prevent path traversal
        import re
        if not re.match(r'^[a-zA-Z0-9_-]+$', talent_id):
            return web.Response(status=403)
        
        try:
            catalog_path = request.query.get('catalog_path', '')
            images_folder = request.query.get('images_folder', '')
            
            if not catalog_path or not images_folder:
                return web.Response(status=400)
            
            # Normalize paths to prevent traversal attacks
            catalog_path = os.path.normpath(catalog_path)
            images_folder = os.path.normpath(images_folder)
            
            # Ensure paths don't escape the node directory
            if '..' in catalog_path or '..' in images_folder:
                return web.Response(status=403)
            
            # Check for thumbnails directory
            thumbnails_dir = os.path.join(os.path.dirname(catalog_path), '.thumbnails')
            thumbnail_path = os.path.join(thumbnails_dir, f"{talent_id}_thumb.jpg")
            
            # Ensure thumbnail path is safe
            thumbnail_path = os.path.normpath(thumbnail_path)
            if os.path.exists(thumbnail_path):
                return web.FileResponse(thumbnail_path)
            
            # If no thumbnail, try to serve original image
            manager = CatalogManager(catalog_path)
            catalog_data = manager.load_catalog()
            
            talent = next((t for t in catalog_data.get('talents', []) if t['id'] == talent_id), None)
            if not talent:
                return web.Response(status=404)
            
            # Try to find the original image
            image_path = talent.get('image_path', '')
            if image_path:
                # Normalize image path for security
                image_path = os.path.normpath(image_path)
                if '..' in image_path:
                    return web.Response(status=403)
                
                full_image_path = os.path.join(os.path.dirname(catalog_path), image_path)
                full_image_path = os.path.normpath(full_image_path)
                
                if os.path.exists(full_image_path):
                    return web.FileResponse(full_image_path)
            
            return web.Response(status=404)
            
        except Exception as e:
            print(f"Morpheus: Error serving thumbnail {talent_id}: {e}")
            return web.Response(status=500)

    @server.PromptServer.instance.routes.get("/morpheus/image/{talent_id}")
    async def get_full_image(request):
        """Endpoint to serve ONLY full-size original images (never thumbnails)"""
        talent_id = request.match_info.get('talent_id')
        
        # Enhanced path security validation
        if not talent_id:
            return web.Response(status=400)
        
        # Normalize and validate talent_id to prevent path traversal
        import re
        if not re.match(r'^[a-zA-Z0-9_-]+$', talent_id):
            return web.Response(status=403)
        
        try:
            catalog_path = request.query.get('catalog_path', '')
            images_folder = request.query.get('images_folder', '')
            
            if not catalog_path or not images_folder:
                return web.Response(status=400)
            
            # Normalize paths to prevent traversal attacks
            catalog_path = os.path.normpath(catalog_path)
            images_folder = os.path.normpath(images_folder)
            
            # Ensure paths don't escape the node directory
            if '..' in catalog_path or '..' in images_folder:
                return web.Response(status=403)
            
            # Load catalog and find talent
            manager = CatalogManager(catalog_path)
            catalog_data = manager.load_catalog()
            
            talent = next((t for t in catalog_data.get('talents', []) if t['id'] == talent_id), None)
            if not talent:
                return web.Response(status=404)
            
            # Serve ONLY the original image (never thumbnail)
            image_path = talent.get('image_path', '')
            if image_path:
                # Normalize image path for security
                image_path = os.path.normpath(image_path)
                if '..' in image_path:
                    return web.Response(status=403)
                
                full_image_path = os.path.join(os.path.dirname(catalog_path), image_path)
                full_image_path = os.path.normpath(full_image_path)
                
                if os.path.exists(full_image_path):
                    return web.FileResponse(full_image_path)
            
            return web.Response(status=404)
            
        except Exception as e:
            print(f"Morpheus: Error serving full image {talent_id}: {e}")
            return web.Response(status=500)

    @server.PromptServer.instance.routes.post("/morpheus/upload")
    async def upload_talent_image(request):
        """Upload talent image file"""
        try:
            reader = await request.multipart()
            field = await reader.next()
            
            if field.name != 'image':
                return web.json_response({"error": "Expected 'image' field"}, status=400)
            
            # Read file data
            filename = field.filename
            if not filename:
                return web.json_response({"error": "No filename provided"}, status=400)
            
            # Validate file extension
            allowed_extensions = {'.jpg', '.jpeg', '.png'}
            file_ext = os.path.splitext(filename)[1].lower()
            if file_ext not in allowed_extensions:
                return web.json_response({"error": "Only JPG and PNG files are allowed"}, status=400)
            
            # Create temp directory if it doesn't exist
            temp_dir = os.path.join(NODE_DIR, '.temp_uploads')
            os.makedirs(temp_dir, exist_ok=True)
            
            # Generate unique temp filename
            import uuid
            temp_filename = f"temp_{uuid.uuid4().hex}{file_ext}"
            temp_path = os.path.join(temp_dir, temp_filename)
            
            # Save uploaded file
            with open(temp_path, 'wb') as f:
                while True:
                    chunk = await field.read_chunk()
                    if not chunk:
                        break
                    f.write(chunk)
            
            return web.json_response({
                "status": "success",
                "temp_filename": temp_filename,
                "original_filename": filename
            })
            
        except Exception as e:
            import traceback
            print(f"Morpheus: Error in upload_talent_image: {traceback.format_exc()}")
            return web.json_response({"error": str(e)}, status=500)

    @server.PromptServer.instance.routes.post("/morpheus/save_talent")
    async def save_talent_metadata(request):
        """Save talent with metadata to catalog"""
        try:
            data = await request.json()
            
            # Validate required fields
            required_fields = ['temp_filename', 'name', 'gender', 'age_group', 'ethnicity']
            for field in required_fields:
                if not data.get(field):
                    return web.json_response({"error": f"Missing required field: {field}"}, status=400)
            
            # Generate unique talent ID
            import uuid
            import re
            talent_name = data['name']
            base_id = re.sub(r'[^a-zA-Z0-9_]', '_', talent_name.lower())
            talent_id = f"{base_id}_{uuid.uuid4().hex[:8]}"
            
            # Move temp file to images directory
            temp_dir = os.path.join(NODE_DIR, '.temp_uploads')
            temp_path = os.path.join(temp_dir, data['temp_filename'])
            
            if not os.path.exists(temp_path):
                return web.json_response({"error": "Temp file not found"}, status=404)
            
            # Determine final image filename with duplicate check
            images_dir = os.path.join(NODE_DIR, 'catalog', 'images')
            os.makedirs(images_dir, exist_ok=True)
            
            file_ext = os.path.splitext(data['temp_filename'])[1]
            base_filename = f"{talent_id}{file_ext}"
            final_filename = base_filename
            final_path = os.path.join(images_dir, final_filename)
            
            # Check for duplicates and modify filename if needed
            counter = 1
            while os.path.exists(final_path):
                name_part = talent_id
                final_filename = f"{name_part}_{counter}{file_ext}"
                final_path = os.path.join(images_dir, final_filename)
                counter += 1
            
            # Move file from temp to final location
            import shutil
            shutil.move(temp_path, final_path)
            
            # Create talent entry
            talent_entry = {
                "id": talent_id,
                "name": data['name'],
                "gender": data['gender'],
                "age_group": data['age_group'],
                "ethnicity": data['ethnicity'],
                "skin_tone": "unknown",  # Could be added to form later
                "hair_color": data.get('hair_color', ''),
                "hair_style": data.get('hair_style', ''),
                "eye_color": data.get('eye_color', ''),
                "body_type": "unknown",  # Could be added to form later
                "freckles": False,  # Could be added to form later
                "tags": data.get('tags', []),
                "description": data.get('description', ''),
                "image_path": f"images/{final_filename}",
                "copyright": "User Upload",
                "download_url": "",
                "rating": 0.0,
                "portfolio_size": 0,
                "is_favorite": False
            }
            
            # Load and update catalog
            catalog_path = os.path.join(NODE_DIR, 'catalog', 'catalog.json')
            manager = CatalogManager(catalog_path)
            catalog_data = manager.load_catalog()
            
            if not catalog_data:
                catalog_data = {
                    "version": "1.0",
                    "description": "Morpheus Model Management Talent Catalog",
                    "created": "2025-09-14",
                    "last_updated": "2025-09-14",
                    "talents": []
                }
            
            # Add new talent to catalog
            catalog_data["talents"].append(talent_entry)
            
            # Update last_updated timestamp
            from datetime import datetime
            catalog_data["last_updated"] = datetime.now().strftime("%Y-%m-%d")
            
            # Save updated catalog
            manager.save_catalog(catalog_data)
            
            # Generate thumbnail
            try:
                from PIL import Image
                with Image.open(final_path) as img:
                    # Create thumbnail
                    thumbnail_size = (150, 150)
                    img.thumbnail(thumbnail_size, Image.LANCZOS)
                    
                    # Save thumbnail
                    thumbnails_dir = os.path.join(NODE_DIR, 'catalog', '.thumbnails')
                    os.makedirs(thumbnails_dir, exist_ok=True)
                    thumbnail_path = os.path.join(thumbnails_dir, f"{talent_id}_thumb.jpg")
                    
                    # Convert to RGB if needed (for PNG with transparency)
                    if img.mode in ('RGBA', 'LA', 'P'):
                        background = Image.new('RGB', img.size, (255, 255, 255))
                        if img.mode == 'P':
                            img = img.convert('RGBA')
                        if img.mode in ('RGBA', 'LA'):
                            background.paste(img, mask=img.split()[-1])
                            img = background
                    
                    img.save(thumbnail_path, 'JPEG', quality=85)
            except Exception as thumb_error:
                print(f"Morpheus: Error generating thumbnail: {thumb_error}")
                # Continue anyway, thumbnail will be generated on demand
            
            return web.json_response({
                "status": "success",
                "talent_id": talent_id,
                "message": "Talent saved successfully"
            })
            
        except Exception as e:
            import traceback
            print(f"Morpheus: Error in save_talent_metadata: {traceback.format_exc()}")
            return web.json_response({"error": str(e)}, status=500)

    @server.PromptServer.instance.routes.post("/morpheus/ui_state")
    async def set_ui_state(request):
        try:
            data = await request.json()
            node_id = str(data.get("node_id"))
            gallery_id = data.get("gallery_id")
            state = data.get("state", {})
            
            if not node_id or not gallery_id:
                return web.json_response({"status": "error", "message": "node_id or gallery_id required"}, status=400)
            
            node_key = f"{gallery_id}_{node_id}"
            ui_states = load_ui_state()
            if node_key not in ui_states:
                ui_states[node_key] = {}
            ui_states[node_key].update(state)
            save_ui_state(ui_states)
            
            return web.json_response({"status": "ok"})
            
        except Exception as e:
            return web.json_response({"status": "error", "message": str(e)}, status=500)

    @server.PromptServer.instance.routes.get("/morpheus/ui_state")
    async def get_ui_state(request):
        try:
            node_id = request.query.get('node_id')
            gallery_id = request.query.get('gallery_id')
            
            if not node_id or not gallery_id:
                return web.json_response({"error": "node_id or gallery_id required"}, status=400)
            
            node_key = f"{gallery_id}_{node_id}"
            ui_states = load_ui_state()
            node_state = ui_states.get(node_key, {
                "selected_talent_id": "",
                "filters": {
                    "name": "",
                    "tags": "",
                    "logic": "OR",
                    "gender": "",
                    "age_group": "",
                    "ethnicity": ""
                }
            })
            
            return web.json_response(node_state)
            
        except Exception as e:
            return web.json_response({"status": "error", "message": str(e)}, status=500)

    @server.PromptServer.instance.routes.post("/morpheus/favorite")
    async def toggle_favorite(request):
        try:
            data = await request.json()
            talent_id = data.get("talent_id")
            catalog_path = data.get("catalog_path", "catalog/catalog.json")
            
            if not talent_id:
                return web.json_response({"error": "talent_id required"}, status=400)
            
            # Resolve catalog path relative to node directory
            if not os.path.isabs(catalog_path):
                catalog_path = os.path.join(NODE_DIR, catalog_path)
            
            # Initialize catalog manager and load catalog
            manager = CatalogManager(catalog_path)
            catalog_data = manager.load_catalog()
            
            if not catalog_data:
                return web.json_response({"error": "Could not load catalog"}, status=500)
            
            # Find the talent and toggle favorite status
            talent_found = False
            for talent in catalog_data.get("talents", []):
                if talent.get("id") == talent_id:
                    talent_found = True
                    # Toggle is_favorite field
                    current_favorite = talent.get("is_favorite", False)
                    talent["is_favorite"] = not current_favorite
                    break
            
            if not talent_found:
                return web.json_response({"error": "Talent not found"}, status=404)
            
            # Save the updated catalog
            try:
                manager.save_catalog(catalog_data)
                return web.json_response({
                    "status": "success", 
                    "talent_id": talent_id,
                    "is_favorite": talent["is_favorite"]
                })
            except Exception as e:
                return web.json_response({"error": f"Could not save catalog: {str(e)}"}, status=500)
            
        except Exception as e:
            import traceback
            print(f"Morpheus: Error in toggle_favorite: {traceback.format_exc()}")
            return web.json_response({"error": str(e)}, status=500)

    @server.PromptServer.instance.routes.get("/morpheus/talent/{talent_id}")
    async def get_talent_data(request):
        """Get talent data for editing"""
        try:
            talent_id = request.match_info.get('talent_id')
            
            if not talent_id:
                return web.json_response({"error": "Missing talent_id"}, status=400)
            
            # Validate talent_id format for security
            import re
            if not re.match(r'^[a-zA-Z0-9_-]+$', talent_id):
                return web.json_response({"error": "Invalid talent_id format"}, status=400)
            
            # Load catalog
            catalog_path = os.path.join(NODE_DIR, 'catalog', 'catalog.json')
            manager = CatalogManager(catalog_path)
            catalog_data = manager.load_catalog()
            
            if not catalog_data:
                return web.json_response({"error": "Catalog not found"}, status=404)
            
            # Find talent by id
            talent = None
            for t in catalog_data.get("talents", []):
                if t.get("id") == talent_id:
                    talent = t
                    break
            
            if not talent:
                return web.json_response({"error": "Talent not found"}, status=404)
            
            return web.json_response({
                "status": "success",
                "talent": talent
            })
            
        except Exception as e:
            import traceback
            print(f"Morpheus: Error in get_talent_data: {traceback.format_exc()}")
            return web.json_response({"error": str(e)}, status=500)

    @server.PromptServer.instance.routes.post("/morpheus/delete_talent")
    async def delete_talent(request):
        """Delete talent from catalog and filesystem"""
        try:
            data = await request.json()
            talent_id = data.get('talent_id')
            
            if not talent_id:
                return web.json_response({"error": "Missing talent_id"}, status=400)
            
            # Validate talent_id format for security
            import re
            if not re.match(r'^[a-zA-Z0-9_-]+$', talent_id):
                return web.json_response({"error": "Invalid talent_id format"}, status=400)
            
            # Load catalog
            catalog_path = os.path.join(NODE_DIR, 'catalog', 'catalog.json')
            manager = CatalogManager(catalog_path)
            catalog_data = manager.load_catalog()
            
            if not catalog_data:
                return web.json_response({"error": "Catalog not found"}, status=404)
            
            # Find talent to delete (but don't remove from catalog yet)
            talent_to_delete = None
            talent_index = -1
            talents_list = catalog_data.get("talents", [])
            
            for i, talent in enumerate(talents_list):
                if talent.get("id") == talent_id:
                    talent_to_delete = talent
                    talent_index = i
                    break
            
            if not talent_to_delete:
                return web.json_response({"error": "Talent not found"}, status=404)
            
            # Store original catalog for rollback if file deletion fails
            original_catalog = catalog_data.copy()
            
            # Delete image file with robust security checks
            image_path = talent_to_delete.get('image_path', '')
            if image_path:
                # Validate image path for security
                image_path = os.path.normpath(image_path)
                if '..' in image_path or os.path.isabs(image_path):
                    return web.json_response({"error": "Invalid image path detected"}, status=403)
                
                full_image_path = os.path.join(NODE_DIR, 'catalog', image_path)
                
                # Use realpath for symlink-safe path validation
                try:
                    resolved_path = os.path.realpath(full_image_path)
                    expected_dir = os.path.realpath(os.path.join(NODE_DIR, 'catalog', 'images'))
                    
                    # Check path containment using commonpath
                    if os.path.commonpath([resolved_path, expected_dir]) != expected_dir:
                        return web.json_response({"error": "Path outside allowed directory"}, status=403)
                    
                    # Ensure target is a regular file (not directory or symlink)
                    if os.path.exists(resolved_path):
                        if not os.path.isfile(resolved_path) or os.path.islink(full_image_path):
                            return web.json_response({"error": "Invalid file type for deletion"}, status=403)
                        
                        try:
                            os.remove(resolved_path)
                        except Exception as e:
                            return web.json_response({"error": f"Failed to delete image file: {str(e)}"}, status=500)
                        
                except Exception as e:
                    return web.json_response({"error": f"Path validation failed: {str(e)}"}, status=500)
            
            # Delete thumbnail (also with validation)
            thumbnails_dir = os.path.join(NODE_DIR, 'catalog', '.thumbnails')
            thumbnail_path = os.path.join(thumbnails_dir, f"{talent_id}_thumb.jpg")
            if os.path.exists(thumbnail_path):
                try:
                    resolved_thumb = os.path.realpath(thumbnail_path)
                    expected_thumb_dir = os.path.realpath(thumbnails_dir)
                    
                    if os.path.commonpath([resolved_thumb, expected_thumb_dir]) != expected_thumb_dir:
                        return web.json_response({"error": "Thumbnail path security violation"}, status=403)
                    
                    if os.path.isfile(resolved_thumb):
                        os.remove(resolved_thumb)
                except Exception as e:
                    return web.json_response({"error": f"Failed to delete thumbnail: {str(e)}"}, status=500)
            
            # Only now remove from catalog after successful file deletions
            catalog_data["talents"].pop(talent_index)
            
            # Update catalog
            from datetime import datetime
            catalog_data["last_updated"] = datetime.now().strftime("%Y-%m-%d")
            manager.save_catalog(catalog_data)
            
            return web.json_response({
                "status": "success",
                "message": f"Talent '{talent_to_delete.get('name', talent_id)}' deleted successfully"
            })
            
        except Exception as e:
            import traceback
            print(f"Morpheus: Error in delete_talent: {traceback.format_exc()}")
            return web.json_response({"error": str(e)}, status=500)

    @server.PromptServer.instance.routes.post("/morpheus/update_talent")
    async def update_talent_metadata(request):
        """Update existing talent metadata"""
        try:
            data = await request.json()
            talent_id = data.get('talent_id')
            
            if not talent_id:
                return web.json_response({"error": "Missing talent_id"}, status=400)
            
            # Validate talent_id format for security
            import re
            if not re.match(r'^[a-zA-Z0-9_-]+$', talent_id):
                return web.json_response({"error": "Invalid talent_id format"}, status=400)
            
            # Validate required fields
            required_fields = ['name', 'gender', 'age_group', 'ethnicity']
            for field in required_fields:
                if not data.get(field):
                    return web.json_response({"error": f"Missing required field: {field}"}, status=400)
            
            # Load catalog
            catalog_path = os.path.join(NODE_DIR, 'catalog', 'catalog.json')
            manager = CatalogManager(catalog_path)
            catalog_data = manager.load_catalog()
            
            if not catalog_data:
                return web.json_response({"error": "Catalog not found"}, status=404)
            
            # Find talent to update
            talent_found = False
            for talent in catalog_data.get("talents", []):
                if talent.get("id") == talent_id:
                    talent_found = True
                    # Update talent fields
                    talent["name"] = data['name']
                    talent["gender"] = data['gender']
                    talent["age_group"] = data['age_group']
                    talent["ethnicity"] = data['ethnicity']
                    talent["hair_color"] = data.get('hair_color', '')
                    talent["hair_style"] = data.get('hair_style', '')
                    talent["eye_color"] = data.get('eye_color', '')
                    talent["tags"] = data.get('tags', [])
                    talent["description"] = data.get('description', '')
                    break
            
            if not talent_found:
                return web.json_response({"error": "Talent not found"}, status=404)
            
            # Update timestamp
            from datetime import datetime
            catalog_data["last_updated"] = datetime.now().strftime("%Y-%m-%d")
            
            # Save updated catalog
            manager.save_catalog(catalog_data)
            
            return web.json_response({
                "status": "success",
                "message": f"Talent '{data['name']}' updated successfully"
            })
            
        except Exception as e:
            import traceback
            print(f"Morpheus: Error in update_talent_metadata: {traceback.format_exc()}")
            return web.json_response({"error": str(e)}, status=500)

# Register routes when ComfyUI is available
if COMFYUI_AVAILABLE and server:
    try:
        register_routes()
    except Exception as e:
        print(f"Morpheus: Failed to register routes: {e}")

class MorpheusModelManagement:
    """ComfyUI custom node for talent model management and selection"""
    
    def __init__(self):
        self.catalog_manager = None
        self.node_id = str(uuid.uuid4())
        self.last_selected_talent = None
        
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {},
            "hidden": {
                "unique_id": "UNIQUE_ID",
                "extra_pnginfo": "EXTRA_PNGINFO",
                "selected_talent_id": ("STRING", {"default": "", "multiline": False, "forceInput": True}),
            }
        }
    
    RETURN_TYPES = ("IMAGE", "STRING", "STRING")
    RETURN_NAMES = ("image", "description", "metadata")
    FUNCTION = "select_talent"
    CATEGORY = "Morpheus/Talent"
    
    def select_talent(
        self,
        unique_id=None,
        extra_pnginfo=None,
        selected_talent_id: str = ""
    ) -> Tuple[torch.Tensor, str, str]:
        """Main function called by ComfyUI to select and return talent data"""
        
        # Use fixed paths
        catalog_path = "catalog/catalog.json"
        images_folder = "catalog/images" 
        thumbnail_size = 150
        
        # Resolve paths relative to node directory
        full_catalog_path = os.path.join(NODE_DIR, catalog_path)
        full_images_path = os.path.join(NODE_DIR, images_folder)
        
        # Initialize catalog manager
        if not self.catalog_manager:
            self.catalog_manager = CatalogManager(full_catalog_path)
        
        # Load or generate catalog
        catalog_data = self.catalog_manager.load_catalog()
        if not catalog_data.get("talents"):
            # Create sample catalog if empty
            catalog_data = create_sample_catalog()
            try:
                self.catalog_manager.save_catalog(catalog_data)
            except:
                pass
        
        # Generate thumbnails if needed
        if not self._thumbnails_exist(os.path.dirname(full_catalog_path)):
            self._generate_thumbnails(catalog_data, os.path.dirname(full_catalog_path), thumbnail_size)
        
        # Select talent
        selected_talent = None
        if selected_talent_id:
            selected_talent = next((t for t in catalog_data.get("talents", []) if t["id"] == selected_talent_id), None)
        
        if not selected_talent and catalog_data.get("talents"):
            # Default to first talent if none selected
            selected_talent = catalog_data["talents"][0]
        
        if not selected_talent:
            # Return placeholder if no talent found
            return self._create_placeholder_output()
        
        # Load image
        image_tensor = self._load_talent_image(selected_talent, os.path.dirname(full_catalog_path))
        
        # Generate description
        if not selected_talent.get("description"):
            selected_talent["description"] = self.catalog_manager.generate_description(selected_talent)
        
        # Extract description
        description = selected_talent.get("description", "No description available")
        
        # Format metadata for display
        metadata_lines = []
        metadata_lines.append(f"Name: {selected_talent.get('name', 'Unknown')}")
        metadata_lines.append(f"ID: {selected_talent.get('id', 'N/A')}")
        if selected_talent.get('gender'):
            metadata_lines.append(f"Gender: {selected_talent['gender']}")
        if selected_talent.get('age_group'):
            metadata_lines.append(f"Age Group: {selected_talent['age_group']}")
        if selected_talent.get('ethnicity'):
            metadata_lines.append(f"Ethnicity: {selected_talent['ethnicity']}")
        if selected_talent.get('tags'):
            metadata_lines.append(f"Tags: {', '.join(selected_talent['tags'])}")
        if selected_talent.get('is_favorite'):
            metadata_lines.append(f"Favorite: {selected_talent['is_favorite']}")
        
        metadata_text = "\n".join(metadata_lines)
        
        self.last_selected_talent = selected_talent
        
        return (image_tensor, description, metadata_text)
    
    def _scan_folder_and_generate_catalog(self, images_folder: str, catalog_path: str) -> Dict[str, Any]:
        """Scan images folder and generate automatic catalog"""
        catalog_data = {
            "version": "1.0",
            "description": "Auto-generated Morpheus Model Management Catalog",
            "talents": []
        }
        
        if not os.path.exists(images_folder):
            os.makedirs(images_folder, exist_ok=True)
            return catalog_data
        
        supported_extensions = {'.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.webp'}
        
        for filename in os.listdir(images_folder):
            name, ext = os.path.splitext(filename)
            if ext.lower() in supported_extensions:
                talent_id = f"talent_{name.lower().replace(' ', '_').replace('-', '_')}"
                
                talent_entry = {
                    "id": talent_id,
                    "name": name.replace('_', ' ').replace('-', ' ').title(),
                    "image_path": f"images/{filename}",
                    "description": f"Auto-generated entry for {name}",
                    "tags": ["auto_generated"],
                    "copyright": "Unknown"
                }
                
                catalog_data["talents"].append(talent_entry)
        
        # Save auto-generated catalog
        try:
            if self.catalog_manager:
                self.catalog_manager.save_catalog(catalog_data)
        except Exception as e:
            print(f"Could not save auto-generated catalog: {e}")
        
        return catalog_data
    
    def _thumbnails_exist(self, base_path: str) -> bool:
        """Check if thumbnail directory exists with some thumbnails"""
        thumb_dir = os.path.join(base_path, ".thumbnails")
        if not os.path.exists(thumb_dir):
            return False
        return len(os.listdir(thumb_dir)) > 0
    
    def _generate_thumbnails(self, catalog_data: Dict[str, Any], base_path: str, size: int):
        """Generate thumbnail images for all talents"""
        thumb_dir = os.path.join(base_path, ".thumbnails")
        os.makedirs(thumb_dir, exist_ok=True)
        
        for talent in catalog_data.get("talents", []):
            image_path = os.path.join(base_path, talent["image_path"])
            thumb_path = os.path.join(thumb_dir, f"{talent['id']}_thumb.jpg")
            
            if os.path.exists(image_path) and not os.path.exists(thumb_path):
                try:
                    with Image.open(image_path) as img:
                        # Convert to RGB if necessary
                        if img.mode in ('RGBA', 'LA', 'P'):
                            img = img.convert('RGB')
                        
                        # Create thumbnail
                        img.thumbnail((size, size), Image.Resampling.LANCZOS)
                        img.save(thumb_path, "JPEG", quality=85)
                        
                except Exception as e:
                    print(f"Could not generate thumbnail for {talent['id']}: {e}")
    
    def _load_talent_image(self, talent: Dict[str, Any], base_path: str) -> torch.Tensor:
        """Load talent image and convert to tensor"""
        image_path = os.path.join(base_path, talent["image_path"])
        
        if not os.path.exists(image_path):
            return self._create_placeholder_image()
        
        try:
            with Image.open(image_path) as img:
                # Convert to RGB
                if img.mode != 'RGB':
                    img = img.convert('RGB')
                
                # Convert to numpy array
                img_array = np.array(img).astype(np.float32) / 255.0
                
                # Convert to tensor with batch dimension [1, H, W, C]
                img_tensor = torch.from_numpy(img_array).unsqueeze(0)
                
                return img_tensor
                
        except Exception as e:
            print(f"Error loading image {image_path}: {e}")
            return self._create_placeholder_image()
    
    def _create_placeholder_image(self) -> torch.Tensor:
        """Create a placeholder image tensor"""
        # Create a 512x512 gray placeholder
        placeholder = np.full((512, 512, 3), 0.5, dtype=np.float32)
        return torch.from_numpy(placeholder).unsqueeze(0)
    
    def _create_placeholder_output(self) -> Tuple[torch.Tensor, str, str]:
        """Create placeholder output when no talent is selected"""
        image_tensor = self._create_placeholder_image()
        description = "No talent selected"
        metadata = "No metadata available"
        return (image_tensor, description, metadata)
    
    @classmethod
    def IS_CHANGED(cls, **kwargs):
        """Return hash for caching - node should re-execute when inputs change"""
        # Create hash from relevant inputs
        relevant_inputs = [
            kwargs.get("selected_talent_id", ""),
            kwargs.get("refresh_thumbnails", False)
        ]
        return hash(str(relevant_inputs))

NODE_CLASS_MAPPINGS = {
    "MorpheusModelManagement": MorpheusModelManagement
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "MorpheusModelManagement": "Morpheus Model Management"
}