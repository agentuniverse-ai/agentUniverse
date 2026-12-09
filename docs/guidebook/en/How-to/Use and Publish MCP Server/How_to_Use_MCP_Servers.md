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

- `Parameters: transport, url, command, args, env, and other parameters follow the official MCP specification definitions.

### Worked Example: Floo (Remote Streamable HTTP with Bearer Auth)

[Floo](https://getfloo.com/docs/guides/mcp) is a remote MCP server that lets agents build and run production web apps: hosting, Postgres, auth, scheduled jobs and storage, managed through MCP (40 tools). It uses the Streamable HTTP transport and authenticates with a Floo API key sent as a Bearer token. Pass the token through `connection_kwargs.headers`; the `${FLOO_KEY}` placeholder is resolved from the environment when agentUniverse starts, the same way LLM `api_key` values are configured, so no key is stored in the YAML file.

Set your Floo API key first:

```bash
export FLOO_KEY="your Floo API key"
```

```yaml
name: 'floo_toolkit'
description: |
  Floo MCP toolkit: build and run production web apps with your agent.
  Floo provides hosting, Postgres, auth, scheduled jobs and storage,
  managed through its remote MCP server (40 tools).
transport: 'streamable_http'
url: 'https://api.getfloo.com/mcp'
connection_kwargs:
  headers:
    Authorization: 'Bearer ${FLOO_KEY}'

metadata:
  type: 'TOOLKIT'
  module: 'agentuniverse.agent.action.toolkit.mcp_toolkit'
  class: 'MCPToolkit'
```

This configuration ships with the toolkit demo app as [`floo_toolkit.yaml`](../../../../../examples/sample_apps/toolkit_demo_app/intelligence/agentic/toolkit/floo_toolkit.yaml), wired into the [`demo_agent_with_floo_toolkit`](../../../../../examples/sample_apps/toolkit_demo_app/intelligence/agentic/agent/agent_instance/demo_agent_with_floo_toolkit.yaml) agent. In Step 2 below, add `'floo_toolkit'` under `action` → `toolkit` in any agent configuration to give that agent the Floo tools.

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
