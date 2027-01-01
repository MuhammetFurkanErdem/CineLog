"""Password reset email helper using stdlib smtplib with timeout and clean logging."""
from email.message import EmailMessage
import logging
import smtplib

from config import get_settings

logger = logging.getLogger(__name__)


def send_reset_password_email(to_email: str, reset_token: str) -> bool:
    """Şifre sıfırlama bağlantısını SMTP üzerinden gönderir (token loglara yazılmaz)."""
    settings = get_settings()
    if not settings.smtp_username or not settings.smtp_password:
        logger.warning("SMTP credentials are not configured; reset email not sent.")
        return False

    reset_link = f"{settings.frontend_url.rstrip('/')}/reset-password?token={reset_token}"

    msg = EmailMessage()
    msg["Subject"] = "CineLog - Şifre Sıfırlama Talebi"
    msg["From"] = f"CineLog <{settings.smtp_username}>"
    msg["To"] = to_email

    html_body = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Şifre Sıfırlama</title>
    </head>
    <body style="margin: 0; padding: 0; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #0a0118; color: #ffffff;">
        <table width="100%" border="0" cellspacing="0" cellpadding="0" style="background-color: #0a0118; padding: 40px 0;">
            <tr>
                <td align="center">
                    <table width="600" border="0" cellspacing="0" cellpadding="0" style="background-color: #111111; border-radius: 16px; border: 1px solid rgba(168, 85, 247, 0.2); overflow: hidden;">
                        <tr>
                            <td align="center" style="padding: 40px 0 20px 0; background: linear-gradient(135deg, rgba(168, 85, 247, 0.1) 0%, rgba(236, 72, 153, 0.1) 100%);">
                                <h1 style="color: #ffffff; margin: 0; font-size: 28px; letter-spacing: 2px;">CineLog</h1>
                            </td>
                        </tr>
                        <tr>
                            <td style="padding: 40px;">
                                <h2 style="color: #a855f7; margin-top: 0; font-size: 22px;">Merhaba, Sinemasever!</h2>
                                <p style="color: #cbd5e1; font-size: 16px; line-height: 1.6;">
                                    CineLog hesabınız için bir şifre sıfırlama talebinde bulundunuz. Yeni bir şifre belirlemek için aşağıdaki butona tıklayabilirsiniz.
                                </p>
                                <div style="text-align: center; margin: 36px 0;">
                                    <a href="{reset_link}" style="display: inline-block; background: linear-gradient(to right, #a855f7, #ec4899); color: #ffffff; text-decoration: none; font-weight: bold; font-size: 16px; padding: 14px 32px; border-radius: 8px; letter-spacing: 1px;">
                                        ŞİFREYİ YENİLE
                                    </a>
                                </div>
                                <p style="color: #94a3b8; font-size: 14px; line-height: 1.5; margin-bottom: 0;">
                                    Bu bağlantının geçerlilik süresi <strong>15 dakikadır</strong> ve şifre değiştirildikten sonra tek kullanımlık olarak geçersiz olur.
                                    Bu talebi siz yapmadıysanız bu e-postayı dikkate almayabilirsiniz.
                                </p>
                            </td>
                        </tr>
                        <tr>
                            <td align="center" style="padding: 20px; background-color: #05000c; border-top: 1px solid rgba(255,255,255,0.05);">
                                <p style="color: #64748b; font-size: 12px; margin: 0;">
                                    İyi Seyirler, <strong>CineLog Ekibi</strong>
                                </p>
                            </td>
                        </tr>
                    </table>
                </td>
            </tr>
        </table>
    </body>
    </html>
    """

    msg.set_content(html_body, subtype="html")

    try:
        with smtplib.SMTP(settings.smtp_server, settings.smtp_port, timeout=10) as server:
            server.starttls()
            server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(msg)
        return True
    except Exception as exc:
        logger.error("Failed to send password reset email: %s", exc)
        return False
