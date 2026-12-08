"""TRUSTVAULT Flask CLI administrative bootstrap commands."""

import os

import click
from flask import Flask
from flask.cli import with_appcontext

from app.models import User
from app.services import AuthServiceError, bootstrap_admin_user, reset_admin_password


def _run_bootstrap_admin(name: str | None, email: str | None) -> None:
    """Execute one-time admin bootstrap using env vars or hidden interactive prompts."""
    if User.query.filter_by(role="admin").first() is not None:
        raise click.ClickException(
            "Bootstrap refused: an administrator account already exists."
        )

    resolved_name = (
        name
        or os.getenv("TRUSTVAULT_ADMIN_NAME")
        or click.prompt("Admin full name", type=str)
    )
    resolved_email = (
        email
        or os.getenv("TRUSTVAULT_ADMIN_EMAIL")
        or click.prompt("Admin email address", type=str)
    )
    resolved_password = os.getenv("TRUSTVAULT_ADMIN_PASSWORD")
    if not resolved_password:
        resolved_password = click.prompt(
            "Admin password",
            type=str,
            hide_input=True,
            confirmation_prompt=True,
        )

    try:
        user = bootstrap_admin_user(
            full_name=resolved_name,
            email=resolved_email,
            password=resolved_password,
            confirm_password=resolved_password,
        )
    except AuthServiceError as err:
        raise click.ClickException(err.message) from err
    finally:
        resolved_password = ""

    click.echo(f"Created initial admin account id={user.id} email={user.email} role={user.role}")


@click.command("bootstrap-admin")
@click.option(
    "--name",
    default=None,
    help="Display name for the initial admin account (or set TRUSTVAULT_ADMIN_NAME).",
)
@click.option(
    "--email",
    default=None,
    help="Email address for the initial admin account (or set TRUSTVAULT_ADMIN_EMAIL).",
)
@with_appcontext
def bootstrap_admin_command(name: str | None, email: str | None) -> None:
    """Secure one-time CLI bootstrap to create the initial admin account."""
    _run_bootstrap_admin(name, email)


@click.command("create-admin")
@click.option(
    "--name",
    default=None,
    help="Display name for the initial admin account (or set TRUSTVAULT_ADMIN_NAME).",
)
@click.option(
    "--email",
    default=None,
    help="Email address for the initial admin account (or set TRUSTVAULT_ADMIN_EMAIL).",
)
@with_appcontext
def create_admin_command(name: str | None, email: str | None) -> None:
    """Alias for bootstrap-admin (one-time admin bootstrap without CLI password flags)."""
    _run_bootstrap_admin(name, email)


@click.command("reset-admin-password")
@click.option(
    "--email",
    default=None,
    help="Email address of the existing admin account.",
)
@with_appcontext
def reset_admin_password_command(email: str | None) -> None:
    """Securely reset the password of an existing admin account via hidden prompt."""
    resolved_email = (
        email
        or click.prompt("Existing admin email address", type=str)
    ).strip().lower()

    admin_user = User.query.filter_by(email=resolved_email, role="admin").first()
    if admin_user is None:
        raise click.ClickException(
            "No matching administrator account found for this email address."
        )

    new_password = ""
    confirm_password = ""
    try:
        new_password = click.prompt(
            "New admin password",
            type=str,
            hide_input=True,
        )
        confirm_password = click.prompt(
            "Confirm new admin password",
            type=str,
            hide_input=True,
        )
        updated = reset_admin_password(
            email=resolved_email,
            new_password=new_password,
            confirm_password=confirm_password,
        )
    except AuthServiceError as err:
        raise click.ClickException(err.message) from err
    finally:
        new_password = ""
        confirm_password = ""

    click.echo(
        f"Updated password for existing admin account id={updated.id} email={updated.email}"
    )


def register_cli_commands(flask_app: Flask) -> None:
    """Attach TRUSTVAULT operational CLI commands to the Flask app."""
    flask_app.cli.add_command(bootstrap_admin_command)
    flask_app.cli.add_command(create_admin_command)
    flask_app.cli.add_command(reset_admin_password_command)
