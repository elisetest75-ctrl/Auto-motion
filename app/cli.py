from __future__ import annotations

import argparse

from app.exceptions import PipelineError
from app.pipeline import PipelineService


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Automated pipeline for viral vertical video assets.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_job = subparsers.add_parser("create-job", help="Create a new job from a local post.txt file.")
    create_job.add_argument("--post", required=True, help="Path to a local text file with the Telegram post.")
    create_job.add_argument("--job-id", help="Optional explicit job id.")

    run_step = subparsers.add_parser("run-step", help="Run a single pipeline step.")
    run_step.add_argument("step", choices=["script", "timings", "scenes"])
    run_step.add_argument("--job", help="Optional job id. Latest job is used if omitted.")

    run_all = subparsers.add_parser("run-all-until-wait", help="Run steps until waiting for audio or completed.")
    run_all.add_argument("--job", help="Optional job id. Latest job is used if omitted.")

    resume = subparsers.add_parser("resume", help="Resume a job from available artifacts.")
    resume.add_argument("--job", help="Optional job id. Latest job is used if omitted.")

    render_preview = subparsers.add_parser(
        "render-scene-preview",
        help="Build a standalone HTML preview for one generated scene.",
    )
    render_preview.add_argument("scene_id", help="Scene id from scene_plan.json, for example scene-19.")
    render_preview.add_argument("--job", help="Optional job id. Latest job is used if omitted.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    service = PipelineService()

    try:
        if args.command == "create-job":
            manifest = service.create_job(args.post, job_id=args.job_id)
            print(f"Created job: {manifest.job_id}")
            return 0
        if args.command == "run-step":
            manifest = service.run_step(args.step, job_id=args.job)
            print(f"Finished step '{args.step}' for job {manifest.job_id}. Current step: {manifest.current_step}")
            return 0
        if args.command == "run-all-until-wait":
            manifest = service.run_all_until_wait(job_id=args.job)
            print(f"Job {manifest.job_id} status: {manifest.status}. Current step: {manifest.current_step}")
            return 0
        if args.command == "resume":
            manifest = service.resume(job_id=args.job)
            print(f"Job {manifest.job_id} status: {manifest.status}. Current step: {manifest.current_step}")
            return 0
        if args.command == "render-scene-preview":
            preview_path = service.render_scene_preview(args.scene_id, job_id=args.job)
            print(f"Scene preview saved to {preview_path}")
            return 0
    except PipelineError as exc:
        print(f"Pipeline error: {exc}")
        return 1
    except FileNotFoundError as exc:
        print(f"File error: {exc}")
        return 1

    return 1
