"""Lesson asset progress routes."""

from __future__ import annotations

from flask import request
from flask_restx import Namespace, Resource
from studio_core.enums import AssetState, AssetType
from studio_core.orgs import request_organization

from .contracts import register_models
from .models import Lesson, LessonAsset, Organization, db

_ASSET_TYPES = frozenset(e.value for e in AssetType)
_ASSET_STATES = frozenset(e.value for e in AssetState)


def _get_org_or_abort(ns: Namespace, org_key: str):
    org = Organization.query.filter_by(key=org_key).first()
    if not org:
        ns.abort(404, f"Organization '{org_key}' not found")
    return org


def _lesson_or_abort(ns: Namespace, lesson_id: int, org_id: int) -> Lesson:
    lesson = db.session.get(Lesson, lesson_id)
    if not lesson or lesson.chapter.course.organization_id != org_id:
        ns.abort(404, "Lesson not found")
    return lesson


def _snapshot(asset: LessonAsset) -> dict:
    return {
        "id": asset.id,
        "lesson_id": asset.lesson_id,
        "asset_type": asset.asset_type,
        "state": asset.state,
        "notes": asset.notes,
    }


def make_namespace(record, *, path: str = "/lessons") -> Namespace:
    ns = Namespace("lesson-assets", description="Lesson asset progress", path=path)

    models = register_models(ns)
    asset_model = models["lesson_asset"]
    asset_update = models["asset_update"]

    @ns.route("/<int:lesson_id>/assets")
    @ns.response(404, "Lesson not found")
    class LessonAssetList(Resource):
        @ns.marshal_list_with(asset_model)
        def get(self, lesson_id: int):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            _lesson_or_abort(ns, lesson_id, org.id)
            return (
                LessonAsset.query.filter_by(lesson_id=lesson_id)
                .order_by(LessonAsset.asset_type)
                .all()
            )

    @ns.route("/<int:lesson_id>/assets/<string:asset_type>")
    @ns.response(404, "Lesson not found")
    class LessonAssetDetail(Resource):
        @ns.expect(asset_update)
        @ns.marshal_with(asset_model)
        def put(self, lesson_id: int, asset_type: str):
            org_key = request_organization()
            org = _get_org_or_abort(ns, org_key)
            _lesson_or_abort(ns, lesson_id, org.id)

            if asset_type not in _ASSET_TYPES:
                ns.abort(400, f"Invalid asset_type '{asset_type}'")

            data = request.get_json() or {}
            state = (data.get("state") or "").strip()
            if state not in _ASSET_STATES:
                ns.abort(400, f"Invalid state '{state}'")

            asset = LessonAsset.query.filter_by(
                lesson_id=lesson_id, asset_type=asset_type
            ).first()
            before = _snapshot(asset) if asset else None

            if not asset:
                asset = LessonAsset(lesson_id=lesson_id, asset_type=asset_type, state=state)
                db.session.add(asset)
            else:
                asset.state = state

            if "notes" in data:
                asset.notes = data["notes"]

            db.session.flush()
            record(
                organization=org_key,
                entity_type="lesson_asset",
                entity_id=f"{lesson_id}/{asset_type}",
                action="updated",
                before=before,
                after=_snapshot(asset),
            )
            db.session.commit()
            return asset

    return ns
