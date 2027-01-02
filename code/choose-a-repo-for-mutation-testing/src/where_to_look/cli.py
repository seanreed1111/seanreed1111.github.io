"""``where-to-look FOLDER ...`` prints the files with the most decisions in each project."""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, CliPositionalArg, SettingsConfigDict

from where_to_look.scan import FileReport, scan

HEADER = f"{'decisions':>9}  {'decorated':>9}  {'test files':>10}  file"


class Settings(BaseSettings):
    """List the files that make the most decisions. Reads the code, never runs it."""

    model_config = SettingsConfigDict(
        env_prefix="WHERE_TO_LOOK_", cli_parse_args=True, cli_kebab_case=True
    )

    projects: CliPositionalArg[list[Path]] = Field(description="folders, one for each project")
    top: int = Field(default=5, ge=1, description="how many files to show for each project")


def line(report: FileReport) -> str:
    talks_to = f"  ({', '.join(report.talks_to)})" if report.talks_to else ""
    return (
        f"{report.decisions:>9}  {report.out_of_reach:>9}  {report.test_files:>10}  "
        f"{report.path}{talks_to}"
    )


def main() -> None:
    settings = Settings()  # the command line fills it in
    if missing := [str(project) for project in settings.projects if not project.is_dir()]:
        raise SystemExit(f"where-to-look: no such folder: {', '.join(missing)}")
    for project in settings.projects:
        print(f"\n{project.resolve().name}\n{HEADER}")
        for report in scan(project)[: settings.top]:
            print(line(report))
