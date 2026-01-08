# AI 对比工具

自动向多个 AI（千问、豆包、问小白）提问并对比答案。

## 功能特点

- 🚀 一条命令完成所有操作
- 💾 自动保存登录状态，只需登录一次
- 📊 生成美观的 HTML 对比报告
- 🔑 支持豆包 API（无需验证码）
- ⏱️ 自动等待 AI 回答完成

## 支持的 AI

| AI | 方式 | 状态 |
|---|---|---|
| 千问 | 浏览器自动化 | ✅ |
| 豆包 | API | ✅ |
| 问小白 | 浏览器自动化 | ✅ |

## 安装

```bash
# 克隆项目
git clone https://github.com/yourusername/ai-compare-tool.git
cd ai-compare-tool

# 安装依赖
pip install -r requirements.txt

# 安装 Playwright（首次使用）
playwright install chromium
```

## 配置

### 豆包 API Key（可选但推荐）

豆包使用 API 调用，需要设置 API Key：

```bash
# 方式1：环境变量（推荐）
export ARK_API_KEY="你的API_Key"

# 方式2：首次运行时输入，会自动保存
python ai_compare.py "测试问题" --ai doubao
```

获取豆包 API Key：[火山引擎 Ark](https://ark.cn-beijing.volces.com/)

### 登录 AI 网站（千问、问小白）

首次使用需要登录：

```bash
python ai_compare.py --login
```

在打开的浏览器中分别登录千问和问小白，登录后关闭浏览器即可。

## 使用方法

### 基本使用

```bash
# 查询所有 AI
python ai_compare.py "你的问题"

# 显示浏览器窗口
python ai_compare.py "你的问题" --no-headless

# 只查询特定 AI
python ai_compare.py "你的问题" --ai qianwen
python ai_compare.py "你的问题" --ai doubao
python ai_compare.py "你的问题" --ai wenxiaobai
```

### 高级选项

```bash
# 交互模式（处理验证码）
python ai_compare.py "你的问题" --interactive

# 登录模式
python ai_compare.py --login

# 组合使用
python ai_compare.py "你的问题" --no-headless --interactive
```

## 输出结果

结果保存在 `~/.ai_compare_data/results.html`，在浏览器中打开即可查看对比表格。

## 项目结构

```
ai-compare-tool/
├── ai_compare.py          # 主程序
├── requirements.txt        # 依赖列表
├── README.md              # 项目说明
├── .gitignore             # Git 忽略文件
└── .env.example           # 环境变量示例
```

## 数据存储

```
~/.ai_compare_data/
├── edge_profile/          # Edge 浏览器配置
├── doubao_api_key.txt     # 豆包 API Key
└── results.html           # 最新结果
```

## 依赖项

- Python 3.8+
- Playwright
- aiohttp

## 注意事项

1. 首次使用需要登录千问和问小白
2. 豆包推荐使用 API，无需登录
3. 登录状态会自动保存
4. 建议使用 `--no-headless` 参数查看运行过程

## 许可证

MIT License

## 贡献

欢迎提交 Issue 和 Pull Request！
