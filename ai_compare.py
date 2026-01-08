#!/usr/bin/env python3
"""
AI 对比工具 - 自动向多个 AI 提问并对比答案

使用方法：
    python ai_compare.py "你的问题"

首次运行时会打开浏览器，需要手动登录各 AI 网站。
之后会保存登录状态，再次运行可直接使用。
"""

import asyncio
import sys
import json
import argparse
import os
from pathlib import Path
from datetime import datetime
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout
import aiohttp

# AI 网站配置
AI_SITES = {
    "qianwen": {
        "name": "千问",
        "url": "https://www.qianwen.com/chat",
        "input_selector": "textarea[placeholder*='请输入'], textarea[class*='input'], [contenteditable='true']",
        "send_selector": "button[class*='send'], button[class*='submit'], button:has-text('发送')",
        "answer_selector": ".message-content, [class*='message'], [class*='answer']",
        "use_api": False,
    },
    "doubao": {
        "name": "豆包",
        "url": "https://www.doubao.com/chat/?from_login=1",
        "input_selector": "textarea[placeholder*='请输入'], textarea[class*='input'], [contenteditable='true']",
        "send_selector": "button[class*='send'], button[class*='submit'], button:has-text('发送')",
        "answer_selector": ".message-content, [class*='message'], [class*='answer'], .bot-message",
        "use_api": True,
        "api_url": "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
        "api_model": "doubao-seed-1-6-251015",
    },
    "wenxiaobai": {
        "name": "问小白",
        "url": "https://www.wenxiaobai.com/",
        "input_selector": "textarea[placeholder*='请输入'], textarea[class*='input'], [contenteditable='true']",
        "send_selector": "button[class*='send'], button[class*='submit'], button:has-text('发送')",
        "answer_selector": ".message-content, [class*='message'], [class*='answer']",
        "use_api": False,
    }
}

# 存储路径
USER_DATA_DIR = Path.home() / ".ai_compare_data"
USER_DATA_DIR.mkdir(exist_ok=True)
STATE_FILE = USER_DATA_DIR / "browser_state.json"
RESULTS_FILE = USER_DATA_DIR / "results.html"
API_KEY_FILE = USER_DATA_DIR / "doubao_api_key.txt"


async def call_doubao_api(question, api_key):
    """调用豆包 API"""
    site = AI_SITES["doubao"]

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}"
    }

    data = {
        "model": site["api_model"],
        "max_completion_tokens": 65535,
        "messages": [
            {
                "role": "user",
                "content": question
            }
        ]
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(site["api_url"], headers=headers, json=data, timeout=60) as response:
                if response.status == 200:
                    result = await response.json()
                    answer = result["choices"][0]["message"]["content"]
                    return {
                        "success": True,
                        "answer": answer,
                        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    }
                else:
                    error_text = await response.text()
                    return {"error": f"API 调用失败 (状态码 {response.status}): {error_text}"}
    except asyncio.TimeoutError:
        return {"error": "API 调用超时"}
    except Exception as e:
        return {"error": f"API 调用出错: {str(e)}"}


def get_doubao_api_key():
    """获取豆包 API Key"""
    if API_KEY_FILE.exists():
        return API_KEY_FILE.read_text().strip()

    # 从环境变量获取
    api_key = os.environ.get("ARK_API_KEY")
    if api_key:
        return api_key

    return None


def save_doubao_api_key(api_key):
    """保存豆包 API Key"""
    API_KEY_FILE.write_text(api_key)
    print(f"✅ API Key 已保存到: {API_KEY_FILE}")


async def extract_answer_only(page, site):
    """只提取答案，不进行其他操作"""
    try:
        # 等待一下确保答案加载
        await page.wait_for_timeout(2000)

        # 提取答案
        answers = await page.query_selector_all(site["answer_selector"])
        final_answer = ""

        if answers:
            # 获取最后一个非空消息
            for ans in reversed(answers[-5:]):
                text = await ans.inner_text()
                if text.strip() and len(text.strip()) > 20:
                    final_answer = text.strip()
                    break

        if not final_answer:
            return {"error": "未获取到答案"}

        return {
            "success": True,
            "answer": final_answer,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
    except Exception as e:
        return {"error": f"提取答案失败: {str(e)}"}


async def ask_ai(page, ai_key, question, timeout=60000, interactive=False):
    """向单个 AI 提问并获取答案"""
    site = AI_SITES[ai_key]

    try:
        # 访问网站
        await page.goto(site["url"], wait_until="networkidle")
        await page.wait_for_timeout(2000)

        # 查找输入框
        input_box = None
        for selector in [site["input_selector"], "textarea", "[contenteditable='true']"]:
            try:
                input_box = await page.wait_for_selector(selector, timeout=5000)
                if input_box:
                    break
            except:
                continue

        if not input_box:
            return {"error": "未找到输入框，可能页面结构已变化或需要登录"}

        # 输入问题
        try:
            await input_box.click()
            await input_box.fill(question)
        except:
            # 尝试使用键盘输入
            await page.keyboard.type(question)

        await page.wait_for_timeout(1000)

        # 豆包交互模式：先尝试自动发送，如果失败则暂停
        if ai_key == "doubao" and interactive:
            print(f"   ⏸️  {site['name']} 交互模式已启用")

            # 先尝试点击发送
            sent = False
            for selector in [site["send_selector"], "button:has-text('发送')", "button:has-text('Send')"]:
                try:
                    send_btn = await page.wait_for_selector(selector, timeout=3000)
                    if send_btn:
                        await send_btn.click()
                        sent = True
                        await page.wait_for_timeout(1000)
                        break
                except:
                    continue

            if not sent:
                await page.keyboard.press("Enter")
                await page.wait_for_timeout(1000)

            # 检测是否出现验证码
            captcha_selectors = [
                "img[src*='captcha']",
                "img[src*='verify']",
                ".captcha",
                "[class*='captcha']",
                "[class*='verify']",
                "iframe[src*='captcha']",
                "iframe[src*='verify']",
                "[role='presentation']"
            ]

            has_captcha = False
            for selector in captcha_selectors:
                try:
                    if await page.query_selector(selector):
                        has_captcha = True
                        break
                except:
                    pass

            if has_captcha:
                print(f"   ⏸️  检测到验证码！")
                print(f"   💡 请在浏览器中：")
                print(f"      1. 完成图片验证")
                print(f"      2. 等待 AI 回答完成")
                print(f"\n   ⏳ 等待你完成操作，不会自动关闭浏览器...")
                print(f"   💡 完成后在终端按 Enter 继续\n")

                # 等待用户按回车（创建一个标记文件）
                import threading
                done = False

                def wait_for_input():
                    nonlocal done
                    input("   >>> 按 Enter 键继续...")
                    done = True

                # 在单独线程中等待输入
                input_thread = threading.Thread(target=wait_for_input, daemon=True)
                input_thread.start()

                # 等待用户完成
                while not done:
                    await page.wait_for_timeout(1000)

                print("\n   ✅ 继续执行...")

                # 跳过后面的等待，直接提取答案
                return await extract_answer_only(page, site)

        else:
            # 非交互模式或非豆包：正常自动发送
            # 查找并点击发送按钮
            sent = False
            for selector in [site["send_selector"], "button:has-text('发送')", "button:has-text('Send')"]:
                try:
                    send_btn = await page.wait_for_selector(selector, timeout=3000)
                    if send_btn:
                        await send_btn.click()
                        sent = True
                        break
                except:
                    continue

            if not sent:
                # 尝试按回车发送
                await page.keyboard.press("Enter")

        # 等待回答（最多60秒）
        await page.wait_for_timeout(5000)

        # 尝试检测回答是否完成（查找新消息）
        start_time = datetime.now()
        last_content = ""
        stable_count = 0

        while (datetime.now() - start_time).seconds < 60:
            try:
                # 获取当前答案内容
                answers = await page.query_selector_all(site["answer_selector"])
                if answers:
                    current_content = ""
                    for ans in answers[-3:]:  # 只看最后几条消息
                        text = await ans.inner_text()
                        if text.strip():
                            current_content += text + "\n"

                    if current_content == last_content:
                        stable_count += 1
                    else:
                        stable_count = 0
                        last_content = current_content

                    # 如果内容连续3秒没有变化，认为回答完成
                    if stable_count >= 3:
                        break
            except:
                pass

            await page.wait_for_timeout(1000)

        # 提取最终答案
        answers = await page.query_selector_all(site["answer_selector"])
        final_answer = ""

        if answers:
            # 获取最后一个非空消息
            for ans in reversed(answers[-5:]):
                text = await ans.inner_text()
                if text.strip() and len(text.strip()) > 20:
                    final_answer = text.strip()
                    break

        if not final_answer:
            return {"error": "未获取到答案，请检查是否需要登录或等待更长时间"}

        return {
            "success": True,
            "answer": final_answer,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

    except PlaywrightTimeout:
        return {"error": "操作超时，可能是网络问题或页面加载缓慢"}
    except Exception as e:
        return {"error": f"发生错误: {str(e)}"}


async def login_mode():
    """登录模式：只打开浏览器让用户登录，不执行自动化操作"""
    print("\n🔐 登录模式")
    print("=" * 50)
    print("请在打开的浏览器中登录以下 AI 网站：")
    for ai_key, site in AI_SITES.items():
        print(f"  • {site['name']}: {site['url']}")
    print("\n登录步骤：")
    print("  1. 浏览器会自动打开三个 AI 网站")
    print("  2. 在每个网站完成登录")
    print("  3. 登录后关闭浏览器窗口")
    print("  4. 脚本会自动检测并保存登录状态")
    print("=" * 50)
    print("\n⏳ 正在启动浏览器...")

    edge_path = "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"
    profile_dir = USER_DATA_DIR / "edge_profile"

    async with async_playwright() as p:
        browser = await p.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            executable_path=edge_path,
            headless=False,
            args=['--start-maximized'],
            no_viewport=True
        )

        # 打开所有 AI 网站
        for ai_key, site in AI_SITES.items():
            page = await browser.new_page()
            await page.goto(site["url"])

        print("\n✅ 浏览器已打开，请开始登录...")
        print("💡 登录完成后关闭浏览器窗口，脚本会自动继续\n")

        # 等待浏览器关闭（通过检查 pages）
        try:
            while True:
                await asyncio.sleep(1)
                # 检查是否还有打开的页面
                if len(browser.pages) == 0:
                    await asyncio.sleep(2)  # 再等2秒确认
                    break
        except:
            pass

        print("✅ 登录状态已保存！")
        print("📂 保存位置:", profile_dir)
        print("\n现在可以使用以下命令查询 AI：")
        print("  python3 ai_compare.py \"你的问题\" --no-headless\n")


async def main():
    parser = argparse.ArgumentParser(description="AI 对比工具 - 自动向多个 AI 提问并对比答案")
    parser.add_argument("--login", action="store_true",
                        help="登录模式：打开浏览器让用户登录各 AI 网站")
    parser.add_argument("--interactive", action="store_true",
                        help="交互模式：豆包等需要验证的网站暂停让用户手动操作")
    parser.add_argument("question", nargs="?", help="要提问的问题（登录模式不需要）")
    parser.add_argument("--ai", choices=["qianwen", "doubao", "wenxiaobai", "all"], default="all",
                        help="要使用的 AI（默认: all）")
    parser.add_argument("--no-headless", action="store_true",
                        help="显示浏览器窗口（默认为无头模式）")
    args = parser.parse_args()

    # 交互模式必须显示浏览器
    if args.interactive:
        args.no_headless = True

    # 登录模式
    if args.login:
        await login_mode()
        return

    if not args.question:
        parser.error("需要提供问题参数，或使用 --login 进入登录模式")

    question = args.question

    # 确定要查询的 AI
    if args.ai == "all":
        ai_list = list(AI_SITES.keys())
    else:
        ai_list = [args.ai]

    print(f"\n🤖 AI 对比工具")
    print(f"📝 问题: {question}")
    print(f"🔍 查询 AI: {', '.join([AI_SITES[ai]['name'] for ai in ai_list])}")
    print()

    async with async_playwright() as p:
        # 使用系统已安装的 Edge 浏览器
        edge_path = "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"
        profile_dir = USER_DATA_DIR / "edge_profile"

        # 启动 Edge 浏览器（使用持久化上下文自动保存登录状态）
        browser = await p.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            executable_path=edge_path,
            headless=not args.no_headless,
            args=['--start-maximized'],
            no_viewport=True
        )

        if profile_dir.exists() and list(profile_dir.iterdir()):
            print("✅ 已加载已保存的登录状态")
        else:
            print("⚠️  未找到登录状态")
            print("💡 请先运行: python3 ai_compare.py --login\n")
            await browser.close()
            return

        # 收集结果
        results = {}

        # 先处理豆包 API（如果需要）
        doubao_needs_api = "doubao" in ai_list and AI_SITES["doubao"]["use_api"]
        doubao_api_key = None
        if doubao_needs_api:
            doubao_api_key = get_doubao_api_key()
            if not doubao_api_key:
                print("⚠️  豆包需要 API Key")
                print("💡 请设置环境变量 ARK_API_KEY 或首次运行时输入")
                doubao_api_key = input("   >>> 请输入豆包 API Key: ").strip()
                if doubao_api_key:
                    save_doubao_api_key(doubao_api_key)
                else:
                    print("   ❌ 跳过豆包")
                    ai_list = [ai for ai in ai_list if ai != "doubao"]
                    doubao_needs_api = False

        for ai_key in ai_list:
            ai_name = AI_SITES[ai_key]["name"]
            print(f"🔎 正在查询 {ai_name}...")

            # 豆包使用 API
            if ai_key == "doubao" and AI_SITES["doubao"]["use_api"]:
                result = await call_doubao_api(question, doubao_api_key)
            else:
                # 其他 AI 使用浏览器自动化
                page = await browser.new_page()
                result = await ask_ai(page, ai_key, question, interactive=args.interactive)
                await page.close()

            if "error" in result:
                print(f"   ❌ {ai_name}: {result['error']}")
                results[ai_key] = {"error": result["error"]}
            else:
                print(f"   ✅ {ai_name}: 已获取答案 ({len(result['answer'])} 字)")
                results[ai_key] = result

        await browser.close()

    # 生成对比结果
    print("\n📊 生成对比结果...")
    generate_results_html(question, results)

    print(f"\n✅ 完成！结果已保存到: {RESULTS_FILE}")
    print(f"📂 请在浏览器中打开查看")


def generate_results_html(question, results):
    """生成 HTML 对比结果"""
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI 答案对比 - {question[:50]}</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            padding: 20px;
            min-height: 100vh;
        }}
        .container {{
            max-width: 1400px;
            margin: 0 auto;
        }}
        h1 {{
            color: white;
            text-align: center;
            margin-bottom: 30px;
            font-size: 2em;
            text-shadow: 2px 2px 4px rgba(0,0,0,0.3);
        }}
        .question {{
            background: white;
            padding: 20px;
            border-radius: 10px;
            margin-bottom: 20px;
            box-shadow: 0 4px 6px rgba(0,0,0,0.1);
        }}
        .question h2 {{
            color: #667eea;
            margin-bottom: 10px;
        }}
        .question p {{
            font-size: 1.1em;
            line-height: 1.6;
        }}
        .results {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(400px, 1fr));
            gap: 20px;
        }}
        .result-card {{
            background: white;
            border-radius: 10px;
            overflow: hidden;
            box-shadow: 0 4px 6px rgba(0,0,0,0.1);
        }}
        .result-header {{
            padding: 15px 20px;
            color: white;
            font-weight: bold;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        .result-header.qianwen {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); }}
        .result-header.doubao {{ background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%); }}
        .result-header.wenxiaobai {{ background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%); }}
        .result-body {{
            padding: 20px;
            line-height: 1.8;
        }}
        .result-body:empty {{
            padding: 40px;
            text-align: center;
            color: #999;
        }}
        .time {{
            font-size: 0.85em;
            opacity: 0.8;
        }}
        .error {{
            color: #f5576c;
            font-style: italic;
        }}
        .footer {{
            text-align: center;
            color: white;
            margin-top: 30px;
            opacity: 0.8;
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>🤖 AI 答案对比</h1>
        <div class="question">
            <h2>❓ 问题</h2>
            <p>{question}</p>
        </div>
        <div class="results">
"""

    for ai_key, ai_name in [(k, AI_SITES[k]["name"]) for k in AI_SITES.keys()]:
        result = results.get(ai_key, {})
        header_class = ai_key

        html += f'<div class="result-card">'
        html += f'<div class="result-header {header_class}">'
        html += f'<span>{ai_name}</span>'

        if result.get("success"):
            html += f'<span class="time">🕒 {result.get("time", "")}</span>'
        html += f'</div>'

        html += f'<div class="result-body">'

        if result.get("success"):
            answer = result.get("answer", "").replace("<", "&lt;").replace(">", "&gt;")
            html += f'<p>{answer}</p>'
        elif result.get("error"):
            html += f'<p class="error">❌ {result["error"]}</p>'
        else:
            html += '<p class="error">未查询此 AI</p>'

        html += f'</div></div>'

    html += f"""
        </div>
        <div class="footer">
            <p>生成时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>
        </div>
    </div>
</body>
</html>
"""

    RESULTS_FILE.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n⚠️ 用户中断")
        sys.exit(1)
