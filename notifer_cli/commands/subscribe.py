"""Subscribe command."""
import click
import json
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel

from ..client import NotiferClient, parse_timestamp
from ..config import Config

console = Console()


@click.command()
@click.argument("topics")
@click.option("--output", "-o", type=click.Path(), help="Save messages to file (JSONL format)")
@click.option("--since", help="Only show messages since timestamp (ISO format)")
@click.option("--api-key", help="API key for authentication")
@click.option("--topic-token", help="Topic access token for private topics")
@click.option("--server", help="Override server URL")
@click.option("--json", "json_output", is_flag=True, help="Output raw JSON (no formatting)")
def subscribe(topics, output, since, api_key, topic_token, server, json_output):
    """
    Subscribe to topics and receive messages in real-time.

    TOPICS is the name of a topic. From a comma-separated list only the first is used.
    For private topics, use --topic-token with a topic access token.

    \b
    Examples:
      notifer subscribe my-topic
      notifer subscribe my-topic --output messages.jsonl
      notifer subscribe my-topic --since 2025-01-01T00:00:00Z
      notifer subscribe private-topic --topic-token tk_abc123
    """
    output_file = None
    message_count = 0
    try:
        # Load config
        config = Config.load()

        # Override with command options
        if server:
            config.server = server
        if api_key:
            config.api_key = api_key

        # Parse topics
        topic_list = [t.strip() for t in topics.split(",")]

        # Open output file if specified
        if output:
            output_file = open(output, "a")

        # Subscribe to first topic (for now, multi-topic requires multiple connections)
        topic = topic_list[0]
        if len(topic_list) > 1:
            console.print(
                f"[yellow]Note:[/yellow] Subscribing to first topic only: {topic}\n"
                f"Multi-topic support coming soon!"
            )

        client = NotiferClient(config)

        if not json_output:
            console.print(
                Panel(
                    f"[cyan]Subscribed to:[/cyan] {topic}\n"
                    f"[dim]Press Ctrl+C to stop[/dim]",
                    title="Listening",
                    border_style="cyan",
                )
            )

        # Subscribe and process messages
        for message in client.subscribe(topic, since=since, topic_token=topic_token):
            message_count += 1

            # Save to file if specified
            if output_file:
                output_file.write(json.dumps(message) + "\n")
                output_file.flush()

            # Output message
            if json_output:
                # Not through rich: it would wrap long lines and break the JSON
                click.echo(json.dumps(message))
            else:
                # Format message nicely
                timestamp = parse_timestamp(message["timestamp"])
                formatted_time = timestamp.strftime("%Y-%m-%d %H:%M:%S")

                title_text = escape(message.get("title") or "")
                priority_text = f"P{message.get('priority', 3)}"
                tags_text = escape(", ".join(message.get("tags") or []))

                # Priority color: 1 is the most important
                priority = message.get("priority", 3)
                if priority <= 1:
                    priority_color = "red"
                elif priority == 2:
                    priority_color = "yellow"
                else:
                    priority_color = "blue"

                # Build display
                header = f"[{priority_color}]{priority_text}[/{priority_color}]"
                if title_text:
                    header += f" [bold]{title_text}[/bold]"
                header += f" [dim]({formatted_time})[/dim]"

                console.print(f"\n{header}")
                console.print(message["message"], markup=False)

                if tags_text:
                    console.print(f"[dim]Tags: {tags_text}[/dim]")

                console.print("[dim]" + "─" * 60 + "[/dim]")

    except KeyboardInterrupt:
        if not json_output:
            console.print(
                f"\n[green]✓[/green] Received {message_count} message(s). Disconnected."
            )
    except Exception as e:
        console.print(f"[red]✗ Error:[/red] {str(e)}", style="red")
        raise click.Abort()
    finally:
        if output_file:
            output_file.close()
