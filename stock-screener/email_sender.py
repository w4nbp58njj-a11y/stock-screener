"""
邮件发送 (QQ 邮箱 SMTP)
"""
import smtplib
import os
from email.mime.multipart import MIMEMultipart
from email.mime.application import MIMEApplication
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate
from email import encoders
from typing import List


def send_email_with_attachment(
    smtp_host: str,
    smtp_port: int,
    sender: str,
    sender_name: str,
    auth_code: str,
    receiver: str,
    subject: str,
    body: str,
    attachment_path: str,
) -> dict:
    """
    发送邮件 (带任意附件)
    QQ 邮箱配置:
    - smtp_host: smtp.qq.com
    - smtp_port: 465 (SSL) 或 587 (TLS)
    - sender: ryantang2031@qq.com
    - auth_code: 16 位授权码
    """
    # 构造邮件
    msg = MIMEMultipart()
    msg["From"] = formataddr([sender_name, sender])
    msg["To"] = formataddr(["Receiver", receiver])
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)

    # 正文
    msg.attach(MIMEText(body, "html", "utf-8"))

    # 附件 (用 MIMEApplication, 正确设置 MIME 类型)
    with open(attachment_path, "rb") as f:
        file_data = f.read()
        filename = os.path.basename(attachment_path)
        ext = os.path.splitext(attachment_path)[1].lower()

        if ext == ".pdf":
            part = MIMEApplication(file_data, _subtype="pdf")
        elif ext == ".pptx":
            part = MIMEApplication(file_data, _subtype="vnd.openxmlformats-officedocument.presentationml.presentation")
        elif ext == ".xlsx":
            part = MIMEApplication(file_data, _subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        else:
            part = MIMEApplication(file_data, _subtype="octet-stream")

        # 强制附件有正确的 Content-Disposition (filename 用 RFC 2047 编码支持中文)
        part.add_header(
            "Content-Disposition",
            "attachment",
            filename=filename,
        )
        msg.attach(part)

    # 发送
    try:
        smtp = smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=30)
        smtp.login(sender, auth_code)
        smtp.sendmail(sender, [receiver], msg.as_string())
        smtp.quit()
        return {"ok": True, "msg": f"邮件已发送到 {receiver}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


if __name__ == "__main__":
    print("邮件模块就绪")
