"""
email_utils.py

Handles email sending and HTML report generation for Portfolio Agent. Supports Gmail SMTP with Keychain integration and HTML download with embedded charts.
"""

from logging_utils import log
import smtplib
import os
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from email.mime.image import MIMEImage
from email.mime.base import MIMEBase
from email import encoders
import ssl

from typing import Optional, Dict, Any, Union

def send_email(
    summary: Optional[str],
    chart_path: Optional[str],
    recipient_email: Union[str, list[str], None],
    create_download: bool = False,
    attachments: Optional[Dict[str, str]] = None,
    config: Optional[dict] = None,
    html_summary: Optional[str] = None,
    file_attachments: Optional[list] = None,
) -> None:
    """
    Send the portfolio report via email or generate a downloadable HTML file.
    - summary: plain text summary (unused, kept for compatibility)
    - chart_path: path to main chart image
    - recipient_email: recipient(s) for email
    - create_download: if True, generate HTML file instead of sending email
    - attachments: dict of image CIDs to file paths
    - config: configuration dict
    - html_summary: HTML content for the report
    - file_attachments: files to attach (e.g. the interactive report): paths, or
      (path, name shown in the email) pairs
    """

    from datetime import datetime
    log("Starting send_email", "DEBUG", config)
    # Accept html_summary as the only content if provided
    summary_plain = ""
    summary_html = html_summary if html_summary is not None else None
    today_str = datetime.today().strftime('%Y-%m-%d')
    msg = MIMEMultipart('mixed')
    msg['Subject'] = f'Your Portfolio Summary Report ({today_str})'
    msg['From'] = 'portfolio-agent@example.com'
    if isinstance(recipient_email, list):
        msg['To'] = ', '.join(recipient_email)
    else:
        msg['To'] = recipient_email

    # Create the related part for HTML with inline images
    related_part = MIMEMultipart('related')
    alt_part = MIMEMultipart('alternative')
    if summary_html:
        alt_part.attach(MIMEText(summary_html, 'html'))
    else:
        alt_part.attach(MIMEText(summary_plain, 'plain'))
    related_part.attach(alt_part)

    # Attach inline images for main_chart, type_bar, and platform_bar
    if attachments and isinstance(attachments, dict):
        for cid, path in attachments.items():
            try:
                with open(path, 'rb') as f:
                    img = MIMEImage(f.read(), _subtype='png')
                    img.add_header('Content-ID', f'<{cid}>')
                    img.add_header('Content-Disposition', 'inline', filename=os.path.basename(path))
                    related_part.attach(img)
                log(f"Attached image {path} as {cid}", "DEBUG", config)
            except FileNotFoundError as e:
                log(f"Image file not found: {path}: {e}", "WARNING", config)
            except Exception as e:
                log(f"Could not attach image {path}: {e}", "WARNING", config)
    elif chart_path:
        try:
            with open(chart_path, 'rb') as f:
                img = MIMEImage(f.read(), _subtype='png')
                img.add_header('Content-ID', '<main_chart>')
                img.add_header('Content-Disposition', 'inline', filename='portfolio_chart.png')
                related_part.attach(img)
            log(f"Attached fallback chart image {chart_path}", "DEBUG", config)
        except FileNotFoundError as e:
            log(f"Fallback chart image not found: {chart_path}: {e}", "WARNING", config)
        except Exception as e:
            log(f"Could not attach fallback chart image {chart_path}: {e}", "WARNING", config)

    msg.attach(related_part)

    for item in file_attachments or []:
        # Each item is a path, or (path, name shown to the reader).
        path, shown_name = item if isinstance(item, (tuple, list)) else (item, os.path.basename(item))
        try:
            with open(path, 'rb') as f:
                if path.endswith('.html'):
                    part = MIMEBase('text', 'html', charset='utf-8')
                    part.set_payload(f.read())
                    encoders.encode_base64(part)
                else:
                    part = MIMEApplication(f.read())
            part.add_header('Content-Disposition', 'attachment', filename=shown_name)
            msg.attach(part)
            log(f"Attached file {path}", "DEBUG", config)
        except Exception as e:
            log(f"Could not attach file {path}: {e}", "WARNING", config)

    if create_download:
        import base64
        html_path = f"/tmp/portfolio_report_{today_str}.html"
        if summary_html:
            html_out = summary_html
            # Embed images as base64
            if attachments and isinstance(attachments, dict):
                for cid, path in attachments.items():
                    try:
                        with open(path, "rb") as img_f:
                            img_data = img_f.read()
                            img_b64 = base64.b64encode(img_data).decode("utf-8")
                            data_url = f"data:image/png;base64,{img_b64}"
                            html_out = html_out.replace(f'src="cid:{cid}"', f'src="{data_url}"')
                            html_out = html_out.replace(f"src='cid:{cid}'", f"src='{data_url}'")
                    except FileNotFoundError as e:
                        log(f"Image file not found for embedding: {path}: {e}", "WARNING", config)
                    except Exception as e:
                        log(f"Could not embed image {path}: {e}", "WARNING", config)
            # Fallback for main chart if not in attachments
            if chart_path:
                try:
                    with open(chart_path, "rb") as img_f:
                        img_data = img_f.read()
                        img_b64 = base64.b64encode(img_data).decode("utf-8")
                        data_url = f"data:image/png;base64,{img_b64}"
                        html_out = html_out.replace('src="cid:portfolio_chart"', f'src="{data_url}"')
                        html_out = html_out.replace("src='cid:portfolio_chart'", f"src='{data_url}'")
                except FileNotFoundError as e:
                    log(f"Fallback chart image not found for embedding: {chart_path}: {e}", "WARNING", config)
                except Exception as e:
                    log(f"Could not embed fallback chart image {chart_path}: {e}", "WARNING", config)
            with open(html_path, "w", encoding="utf-8") as f:
                f.write(html_out)
            log(f"HTML report generated: file://{html_path}", "INFO", config)
            print(f"\n[HTML report generated: file://{html_path}]")
            print("Open the above link in your browser to view the HTML report.\n")
        else:
            log("No HTML summary available to generate HTML report.", "ERROR", config)
            print("[ERROR] No HTML summary available to generate HTML report.")
        return
    # Only Gmail SMTP path remains
    use_gmail_smtp = False
    gmail_email = None
    gmail_keychain_user = None
    gmail_keychain_service = None
    if config:
        use_gmail_smtp = config.get('use_gmail_smtp', False)
        gmail_email = config.get('gmail_email')
        gmail_keychain_user = config.get('gmail_keychain_user')
        gmail_keychain_service = config.get('gmail_keychain_service')
    log(f"use_gmail_smtp: {use_gmail_smtp}", "DEBUG", config)
    log(f"gmail_email: {gmail_email}", "DEBUG", config)
    log(f"gmail_keychain_user: {gmail_keychain_user}", "DEBUG", config)
    log(f"gmail_keychain_service: {gmail_keychain_service}", "DEBUG", config)
    if use_gmail_smtp and gmail_email and gmail_keychain_user and gmail_keychain_service:
        import subprocess
        try:
            log(f"Fetching Gmail SMTP password from keychain for user '{gmail_keychain_user}' and service '{gmail_keychain_service}'...", "DEBUG", config)
            result = subprocess.run([
                'security', 'find-generic-password', '-a', gmail_keychain_user, '-s', gmail_keychain_service, '-w'
            ], capture_output=True, text=True, check=True)
            gmail_app_password = result.stdout.strip()
            log("Password fetched from keychain.", "DEBUG", config)
        except subprocess.CalledProcessError as e:
            log(f"Keychain subprocess failed: {e}", "ERROR", config)
            print(f"[ERROR] Could not fetch Gmail app password from keychain: {e}")
            raise RuntimeError(f"Could not fetch Gmail app password from keychain: {e}")
        except Exception as e:
            log(f"Could not fetch Gmail app password from keychain: {e}", "ERROR", config)
            print(f"[ERROR] Could not fetch Gmail app password from keychain: {e}")
            raise RuntimeError(f"Could not fetch Gmail app password from keychain: {e}")
        msg['From'] = gmail_email
        context = ssl.create_default_context()
        log("Connecting to Gmail SMTP server...", "INFO", config)
        with smtplib.SMTP_SSL('smtp.gmail.com', 465, context=context) as server:
            log(f"Logging in as {gmail_email}...", "DEBUG", config)
            server.login(gmail_email, gmail_app_password)
            log("Sending message...", "INFO", config)
            server.send_message(msg)
            log("Email sent!", "INFO", config)
    else:
        log("Gmail SMTP config missing or incomplete. Email not sent.", "ERROR", config)
