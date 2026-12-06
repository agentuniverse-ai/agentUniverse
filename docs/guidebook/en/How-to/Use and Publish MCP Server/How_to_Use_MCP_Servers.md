# How to Use MCP Server in agentUniverse
In agentUniverse, you can integrate any MCP Server and make it available as a tool/toolkit for agents by following two steps.

## step1. Use MCPToolkit to Integrate MCP Server as Toolkits
The current version of MCPServer supports three communication modes: Standard Input/Output Stream (stdio), Server-Sent Events (SSE), Streamable HTTP.

Below are YAML configuration examples for each mode:

1) Standard Input/Output Stream (stdio) Mode Example
```yaml
name: 'docx_toolkit'
description: |
  这是一个docx相关的工具集
transport: 'stdio'
command: 'uvx'
args:
  - 'mcp-server-office'

metadata:
  type: 'TOOLKIT'
  module: 'agentuniverse.agent.action.toolkit.mcp_toolkit'
  class: 'MCPToolkit'
```

2) SSE Mode Example
```yaml
name: 'search_toolkit'
description: |
  这是一个搜索相关的工具包
transport: 'sse'
url: 'http://localhost:8000/sse'

metadata:
  type: 'TOOLKIT'
  module: 'agentuniverse.agent.action.toolkit.mcp_toolkit'
  class: 'MCPToolkit'
```

3) Streamable HTTP Mode Example
```yaml
name: 'weather'
transport: 'streamable_http'
url: 'http://localhost:8000/mcp'
metadata:
  type: 'TOOLKIT'
  module: 'agentuniverse.agent.action.toolkit.mcp_toolkit'
  class: 'MCPToolkit'
```

4) Streamable HTTP with Request Headers (Hosted or Authenticated Server)
A hosted MCP server is usually reached over HTTPS and requires an authentication header. `MCPToolkit` merges every key listed under `connection_kwargs` into the connection arguments, so `headers`, `timeout`, and `sse_read_timeout` can be set directly in the YAML:
```yaml
name: 'remote_search_toolkit'
description: |
  A remote MCP server that requires an API token.
transport: 'streamable_http'
url: 'https://example.com/mcp'
connection_kwargs:
  headers:
    Authorization: 'Bearer <your-token>'
  timeout: 30
  sse_read_timeout: 300

metadata:
  type: 'TOOLKIT'
  module: 'agentuniverse.agent.action.toolkit.mcp_toolkit'
  class: 'MCPToolkit'
```
- `connection_kwargs` is merged into the connect arguments, so any option accepted by the Streamable HTTP client (`headers`, `timeout`, `sse_read_timeout`, `session_kwargs`) can be passed without modifying the toolkit class.
- For this transport, `timeout` defaults to 30 seconds and `sse_read_timeout` to 300 seconds.
- `MCPTool` accepts the same `connection_kwargs` field when a single tool is defined instead of a toolkit.

- Parameters: transport, url, command, args, env, connection_kwargs, and other parameters follow the official MCP specification definitions.

A hosted endpoint that follows this pattern is `https://qianyuan.ltd/mcp`: a free starter key covers 15 calls over 30 days, and the thin client used to reach it is open source under the MIT license at <https://github.com/alvinxiao2/qianyuan-guard>.

## step2. Configure MCPToolkit for the Agent to Use MCP Server
After integrating the MCP service in Step 1, you can configure the agent to use the MCPToolkit by adding it to the agent's configuration file under the [`action` → `toolkit`] property.

Here’s a agent configuration that uses the docx MCP Server from Step 1:
```yaml
info:
  name: 'demo_agent_with_mcp_toolkit'
  description: 'A simple demonstration react agent designed to showcase 
  the integration and usage of mcp toolkits.'
profile:
  prompt_version: qwen_react_agent.cn
  llm_model:
    name: 'qwen3-32b'
    stop: 'Observation'
    temperature: 0.1
action:
  toolkit:
    - 'docx_toolkit'
memory:
  name: 'demo_memory'
metadata:
  type: 'AGENT'
  module: 'agentuniverse.agent.template.react_agent_template'
  class: 'ReActAgentTemplate'
```

Additional Resources:  
* Sample Application Code: Refer to the [MCP Sample App](../../../../../examples/sample_apps/toolkit_demo_app).
* MCPToolkit Configuration: See the [configuration file](../../../../../examples/sample_apps/toolkit_demo_app/intelligence/agentic/toolkit/docx_toolkit.yaml).
* Agent Configuration: See the [agent configuration file](../../../../../examples/sample_apps/toolkit_demo_app/intelligence/agentic/agent/agent_instance/demo_agent_with_mcp_toolkit.yaml).  
* Test File: Check the [run script](../../../../../examples/sample_apps/toolkit_demo_app/intelligence/test/run_demo_agent_with_mcp_toolkit.py).

For more details, consult the following documentation: [MCP Toolkit Guide](../../In-Depth_Guides/Tutorials/Toolkit/MCP_Toolkit_Guide.md), [MCP Tool Guide](../../In-Depth_Guides/Tutorials/Tool/MCP_Tool_Guide.md).
