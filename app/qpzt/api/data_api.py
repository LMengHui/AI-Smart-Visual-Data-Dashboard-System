import json

from .. import logger
from ..data import importer, xlsx_reader
from ..errors import ApiError
from ..store import repo_dataset
from .common import note


def _read_upload(req, key="file"):
    upload = req.files.get(key)
    if not upload:
        raise ApiError("请选择要上传的文件")
    content = upload.get("content") or b""
    if not content:
        raise ApiError("上传文件内容为空")
    if len(content) > 32 * 1024 * 1024:
        raise ApiError("单个文件不能超过 32 MB")
    return upload.get("filename") or "upload.csv", content


def register(router):
    @router.get("/datasources", perm="dataset.view")
    def datasources(req):
        return {"rows": repo_dataset.list_datasources()}

    @router.delete("/datasources/{id}", perm="dataset.manage")
    def remove_datasource(req):
        repo_dataset.delete_datasource(req.param("id"))
        note(req, "删除数据源", "数据", req.param("id"), "")
        return {"ok": True}

    @router.get("/datasets", perm="dataset.view")
    def datasets(req):
        rows = repo_dataset.list_datasets(
            group_code=req.arg("group"),
            keyword=req.arg("keyword"),
            status=req.arg("status"),
        )
        return {"rows": rows}

    @router.get("/datasets/{id}", perm="dataset.view")
    def dataset_detail(req):
        dataset = repo_dataset.get_dataset(req.param("id"))
        if not dataset:
            raise ApiError("数据集不存在", 404)
        return dataset

    @router.put("/datasets/{id}", perm="dataset.manage")
    def update_dataset(req):
        dataset = repo_dataset.update_dataset(req.param("id"), req.json())
        note(req, "修改数据集", "数据", dataset["name"] if dataset else "", "")
        return dataset

    @router.delete("/datasets/{id}", perm="dataset.manage")
    def delete_dataset(req):
        target = repo_dataset.get_dataset(req.param("id"), with_fields=False)
        repo_dataset.delete_dataset(req.param("id"))
        note(req, "删除数据集", "数据", target["name"] if target else req.param("id"), "")
        return {"ok": True}

    @router.post("/datasets/preview", perm="dataset.manage")
    def preview_upload(req):
        filename, content = _read_upload(req)
        parsed = xlsx_reader.preview(content, filename, limit=20)
        return {
            "filename": filename,
            "header": parsed["header"],
            "rows": parsed["rows"],
            "fields": parsed["fields"],
            "total": parsed["total"],
        }

    @router.post("/datasets/import", perm="dataset.manage")
    def import_dataset(req):
        filename, content = _read_upload(req)
        parsed = importer.parse_payload(content, filename)
        if not parsed["rows"]:
            raise ApiError("文件里没有数据行")
        result = importer.store_datasource(
            name=req.field("name") or filename,
            filename=filename,
            parsed=parsed,
            group_code=req.field("group_code") or "media",
            refresh_mode=req.field("refresh_mode") or "replace",
            dataset_name=req.field("dataset_name") or req.field("name") or filename,
            operator_id=req.user["id"] if req.user else None,
        )
        note(req, "导入数据集", "数据", req.field("dataset_name") or filename, "共 %d 行" % result["row_count"])
        logger.info("导入数据集 %s，%d 行" % (filename, result["row_count"]))
        return result

    @router.post("/datasets/{id}/refresh", perm="dataset.manage")
    def refresh(req):
        dataset = repo_dataset.get_dataset(req.param("id"), with_fields=False)
        if not dataset:
            raise ApiError("数据集不存在", 404)
        filename, content = _read_upload(req)
        result = importer.refresh_dataset(dataset, content, filename)
        note(req, "刷新数据集", "数据", dataset["name"], "共 %d 行" % result["row_count"])
        return result

    @router.get("/datasets/{id}/preview", perm="dataset.view")
    def preview_rows(req):
        return repo_dataset.preview(
            req.param("id"),
            limit=req.arg_int("limit", 20),
            offset=req.arg_int("offset", 0),
            keyword=req.arg("keyword"),
        )

    @router.get("/datasets/{id}/fields", perm="dataset.view")
    def fields(req):
        return {"rows": repo_dataset.fields_of(req.param("id"))}

    @router.put("/datasets/{id}/fields/{field}", perm="dataset.manage")
    def update_field(req):
        payload = req.json()
        row = repo_dataset.update_field(req.param("id"), req.param("field"), payload)
        if not row:
            raise ApiError("字段不存在", 404)
        note(req, "调整字段口径", "数据", "%s.%s" % (req.param("id"), req.param("field")), json.dumps(payload, ensure_ascii=False))
        return row

    @router.get("/dimensions", perm="dataset.view")
    def dimensions(req):
        dataset_id = req.arg_int("dataset_id", 0) or None
        return {"rows": repo_dataset.list_dimensions(dataset_id)}

    @router.post("/dimensions", perm="dataset.manage")
    def create_dimension(req):
        payload = req.json()
        if not payload.get("code") or not payload.get("field"):
            raise ApiError("维度编码与字段不能为空")
        row = repo_dataset.create_dimension(
            payload["code"],
            payload.get("name") or payload["code"],
            int(payload.get("dataset_id") or 0),
            payload["field"],
            int(payload.get("level_index") or 1),
            payload.get("parent_code") or "",
            payload.get("description") or "",
        )
        note(req, "新增维度", "数据", row["name"], "")
        return row

    @router.put("/dimensions/{id}", perm="dataset.manage")
    def update_dimension(req):
        row = repo_dataset.update_dimension(req.param("id"), req.json())
        if not row:
            raise ApiError("维度不存在", 404)
        return row

    @router.delete("/dimensions/{id}", perm="dataset.manage")
    def delete_dimension(req):
        repo_dataset.delete_dimension(req.param("id"))
        return {"ok": True}

    @router.get("/groups", anonymous=True)
    def groups(req):
        from .. import config

        result = []
        for code, name in config.DEFAULT_GROUPS:
            result.append(
                {
                    "code": code,
                    "name": name,
                    "datasets": len(repo_dataset.list_datasets(group_code=code)),
                }
            )
        return {"rows": result}
