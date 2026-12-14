this is exactly the prototype I would build to demonstrate your COCE architecture and the underlying idea of Microsoft IQ Business Plugins, without depending on Fabric or any IQ product.

And I would make one important architectural decision:

Let the GitHub Copilot SDK agent own planning and orchestration. Let your custom Business Plugin own the business procedure, knowledge dependencies, and domain-specific capabilities.

The agent should not need to understand how Azure AI Search, Wren AI, and your business database work together. That knowledge belongs inside the plugin.

Let's design an implementable solution.

1. What we are building

Imagine a business user asks:

"Why did revenue decline in Switzerland last quarter, and were there any operational issues that contributed?"

Answering requires two fundamentally different types of knowledge.

Structured business data

Revenue by quarter
Revenue by country
Product performance
Customer segments

We retrieve this using Wren AI and the underlying SQL database.

Unstructured business knowledge

Operational incident reports
Management commentary
Business review documents
Known delivery problems

We retrieve this using Azure AI Search.

The agent must combine these sources to produce an evidence-grounded answer.

But here's the key:

The agent shouldn't independently discover and implement the business logic connecting these sources. Your Business Plugin should define that relationship.

2. Proposed architecture

I recommend five logical components.

Component	Technology	Responsibility
Agent Harness	GitHub Copilot SDK	Understand request, plan, invoke capabilities, synthesize answer
Business Plugin Registry	YAML/JSON	Describe available business capabilities
Business Plugin Runtime	TypeScript or Python	Activate capabilities, resolve context, execute procedures
Knowledge Adapter	Azure AI Search	Retrieve relevant documents and evidence
Analytics Adapter	Wren AI + SQL database	Generate, validate, and execute analytical queries

The architecture has two important boundaries.

Agent boundary

The Copilot SDK agent sees business capabilities such as:

investigate_revenue_decline
analyze_sales_performance
explain_operational_variance

It does not need direct access to database credentials, raw SQL execution, or unrestricted search indexes.

Plugin boundary

The plugin understands:

Which business procedure applies.
Which knowledge sources are required.
Which skills to execute.
How to combine structured and unstructured evidence.
Which business definitions and policies must be respected.

This is what makes it a Business Plugin rather than merely a collection of tools.

3. How the execution works

Let's walk through the complete lifecycle.

Step 1: User submits a question

The user asks:

"Why did revenue decline in Switzerland last quarter?"

Your application passes the question to a Copilot SDK session.

Step 2: Copilot SDK plans

The agent determines that it needs to:

Establish the revenue change.
Identify the largest contributors.
Retrieve relevant business commentary.
Compare quantitative evidence with reported events.
Produce an explanation.

The SDK already provides an agent loop capable of reasoning and invoking custom tools.

You do not need to implement another LLM planning engine.

Step 3: Agent discovers the Business Plugin

The agent has access to a tool such as:

discover_business_capabilities

It receives a capability description:

Revenue Performance Investigation

Purpose: Investigate revenue changes by combining financial metrics with operational and management context.

The agent decides to activate it.

Step 4: Plugin activation

The agent calls:

activate_business_capability

With:

Capability ID
User request
Relevant parameters
User identity and authorization context

The plugin runtime loads the capability definition.

For example:

id: revenue-performance-investigation
version: 1.0.0

description: >
  Investigate changes in revenue using
  structured financial data and
  operational business knowledge.

activation:
  intents:
    - investigate_revenue_change
    - explain_financial_variance

skills:
  - calculate_revenue_variance
  - identify_contributing_segments
  - retrieve_operational_context
  - synthesize_business_explanation

context:
  sources:
    - id: financial-data
      adapter: wren-ai
      required: true

    - id: operational-knowledge
      adapter: azure-ai-search
      required: true

businessRules:
  - Use approved revenue definitions
  - Compare equivalent reporting periods
  - Distinguish correlation from causation
  - Cite supporting evidence
  - Do not invent missing financial data

execution:
  strategy: parallel-then-synthesize
  maxToolCalls: 8


This is our custom plugin manifest, not a Microsoft-defined schema.

Notice what we've achieved: The business procedure and its knowledge dependencies are declared independently of the Copilot SDK.

Step 5: Plugin executes the business procedure

The plugin now knows that two knowledge operations are required.

Operation A: Financial analysis

Invoke Wren AI to generate an analytical query.

For example:

"Calculate Switzerland revenue by quarter and product category for the last eight quarters."

Operation B: Operational knowledge retrieval

Invoke Azure AI Search.

For example:

"Find operational incidents, delivery delays, or management commentary relevant to Switzerland revenue during the reporting period."

These operations can execute concurrently once their parameters and permissions have been resolved.

Step 6: Plugin returns evidence

The plugin returns a structured result.

For illustration, assume the systems return the following synthetic evidence:

Evidence	Result
Revenue variance	-12%
Largest contributing segment	Enterprise Services
Operational report	Delivery delays affected two major projects
Management commentary	Revenue recognition was deferred

The plugin should return source identifiers, reporting periods, and provenance alongside these values.

It should not claim that the operational delays caused the entire revenue decline unless the evidence supports that conclusion.

Step 7: Copilot SDK synthesizes the answer

The agent receives the evidence package and produces a business explanation.

It can also request additional information if the initial evidence is insufficient.

This gives us a natural division:

Copilot SDK = Planning and reasoning

Business Plugin = Business procedure and contextual intelligence

4. The most important design choice: How much should the plugin execute?

There are two valid approaches.

Architecture	Plugin responsibility	Agent responsibility
Thin plugin	Expose skills and knowledge-source tools	Plan every retrieval and execution step
Orchestrated plugin	Execute a predefined business procedure using multiple sources	Select capability, plan high-level work, interpret results

For your prototype, I recommend a hybrid.

The Copilot SDK agent performs high-level planning.

The Business Plugin executes a domain-specific procedure but exposes enough intermediate operations for the agent to investigate further.

For example, the agent can invoke:

investigate_revenue_decline: Composite business procedure.
query_business_metrics: Additional structured analysis.
retrieve_business_context: Additional knowledge retrieval.

This gives the agent flexibility without duplicating business logic.

5. Concrete implementation: Project structure

I would build this in TypeScript because it integrates naturally with the GitHub Copilot SDK.

business-plugin-poc/
│
├── src/
│   ├── agent/
│   │   ├── copilot-agent.ts
│   │   └── agent-tools.ts
│   │
│   ├── plugins/
│   │   ├── registry.ts
│   │   ├── runtime.ts
│   │   ├── context-resolver.ts
│   │   └── capability-types.ts
│   │
│   ├── adapters/
│   │   ├── azure-search.ts
│   │   ├── wren-ai.ts
│   │   └── sql-executor.ts
│   │
│   ├── security/
│   │   └── authorization.ts
│   │
│   └── app.ts
│
├── capabilities/
│   └── revenue-investigation/
│       ├── capability.yaml
│       ├── SKILL.md
│       └── evaluation.json
│
├── package.json
└── tsconfig.json


The capabilities directory is your Business Plugin registry.

Each capability is independently defined and versioned.

6. Implement the Azure AI Search adapter

This adapter retrieves operational knowledge.

The Azure AI Search JavaScript SDK supports keyword, vector, hybrid, and filtered search.

For an initial implementation, use keyword search and semantic ranking if configured.

import { SearchClient, AzureKeyCredential } from
  "@azure/search-documents";

const client = new SearchClient(
  process.env.AZURE_SEARCH_ENDPOINT!,
  process.env.AZURE_SEARCH_INDEX!,
  new AzureKeyCredential(
    process.env.AZURE_SEARCH_KEY!
  )
);

export async function retrieveBusinessContext(
  question: string,
  authorizedFilter: string
) {
  const results = await client.search(question, {
    top: 5,
    filter: authorizedFilter,
    select: ["id", "title", "content", "sourceUrl"]
  });

  const evidence = [];

  for await (const result of results.results) {
    evidence.push({
      sourceId: result.document.id,
      title: result.document.title,
      content: result.document.content,
      sourceUrl: result.document.sourceUrl
    });
  }

  return evidence;
}


The index fields are illustrative and must match your deployed schema.

For production, replace the API key with managed identity where appropriate. Also, authorizedFilter must be constructed by trusted server-side authorization logic, never accepted directly from model-generated input.

For your first PoC, I would create an index containing:

Operational incident reports
Business review documents
Management commentary
Approved business procedures

Include metadata for document ownership, reporting period, business unit, source URL, and access scope.

7. Implement the Wren AI adapter

Wren AI is particularly interesting because it already provides a semantic context layer for structured data.

Its architecture includes business models, relationships, instructions, memory, query planning, and execution components.

This makes it a useful substitute for the structured semantic capabilities you would otherwise investigate through Fabric IQ.

Wren AI documents a SQL generation API:

POST https://cloud.getwren.ai/api/v1/generate_sql

It accepts a project ID and natural-language question.

A minimal adapter:

export async function generateBusinessSQL(
  question: string
) {
  const response = await fetch(
    "https://cloud.getwren.ai/api/v1/generate_sql",
    {
      method: "POST",
      headers: {
        Authorization:
          `Bearer ${process.env.WREN_API_KEY}`,
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        projectId: Number(process.env.WREN_PROJECT_ID),
        question
      })
    }
  );

  if (!response.ok) {
    throw new Error(
      `Wren SQL generation failed: ${response.status}`
    );
  }

  const result = await response.json();

  return {
    sql: result.sql,
    threadId: result.threadId
  };
}


This example generates SQL but does not execute it.

That separation is intentional.

Your SQL execution adapter should:

Validate the generated query.
Restrict it to approved tables, columns, and operations.
Enforce row-level security.
Apply query timeouts and result limits.
Execute using a read-only database identity.
Return structured results and execution metadata.

Do not rely on checking whether the SQL string begins with SELECT. Use a proper SQL parser, dialect-aware validation, and database-enforced permissions.

For the prototype, you can use PostgreSQL or SQL Server with a small synthetic sales dataset.

8. Build the Business Plugin Runtime

This is the core of your architecture.

The runtime translates a capability definition into actual knowledge and skill execution.

For the first prototype, implement one composite operation.

import { retrieveBusinessContext } from
  "../adapters/azure-search";

import { generateBusinessSQL } from
  "../adapters/wren-ai";

import { executeApprovedSQL } from
  "../adapters/sql-executor";

export async function investigateRevenue(
  question: string,
  authorizedFilter: string
) {
  const [sqlPlan, documents] = await Promise.all([
    generateBusinessSQL(question),
    retrieveBusinessContext(
      question,
      authorizedFilter
    )
  ]);

  const financialResults =
    await executeApprovedSQL(sqlPlan.sql);

  return {
    capability: "revenue-performance-investigation",
    version: "1.0.0",

    structuredEvidence: {
      sql: sqlPlan.sql,
      rows: financialResults
    },

    unstructuredEvidence: documents,

    instructions: [
      "Use approved financial definitions.",
      "Compare equivalent reporting periods.",
      "Distinguish correlation from causation.",
      "Cite evidence for material claims."
    ]
  };
}


The executeApprovedSQL function is an integration point you must implement with the validation and database controls described above.

This runtime now provides the critical functionality:

One business capability combines multiple knowledge sources and applies a reusable business procedure.

The Copilot SDK agent doesn't need to know the internal implementation.

9. Integrate the plugin with GitHub Copilot SDK

Now we expose the capability as a custom tool.

The SDK supports defineTool, which registers a tool description, parameters, and execution handler.

import {
  CopilotClient,
  defineTool
} from "@github/copilot-sdk";

import { z } from "zod";

import { investigateRevenue } from
  "../plugins/runtime";

const revenuePlugin = defineTool(
  "investigate_revenue_performance",
  {
    description: `
      Investigate revenue performance using
      approved financial data and operational
      knowledge sources.

      Use this capability when the user asks
      why revenue changed, requests variance
      analysis, or needs supporting business
      commentary.
    `,

    parameters: z.object({
      question: z.string(),
      country: z.string().optional(),
      period: z.string().optional()
    }),

    handler: async ({ question }) => {
      // Derived by trusted application authentication.
      const authorizedFilter =
        getAuthorizedSearchFilter();

      return investigateRevenue(
        question,
        authorizedFilter
      );
    }
  }
);

const client = new CopilotClient();

await client.start();

try {
  const session = await client.createSession({
    tools: [revenuePlugin],
    systemMessage: {
      mode: "append",
      content: `
        You are an enterprise business analyst.

        Plan how to answer the user's question.
        Use available business capabilities
        when enterprise evidence is required.

        Do not invent financial values.
        Distinguish verified facts from
        hypotheses and unsupported conclusions.
      `
    }
  });

  const response = await session.sendAndWait({
    prompt:
      "Why did revenue decline in Switzerland last quarter?"
  });

  console.log(response?.data.content);
} finally {
  await client.stop();
}


getAuthorizedSearchFilter() represents application-specific authorization logic, not an SDK function. The host must bind the authenticated principal to the tool execution.

This is the basic pattern. Session configuration details should be checked against the installed SDK version.

What happens now?

The agent receives the question.
The agent plans its response.
It sees the revenue investigation capability.
It invokes the custom tool.
The plugin retrieves structured and unstructured evidence.
The tool returns the evidence package.
The agent synthesizes the answer.

You now have a working Business Plugin-like execution model.

10. But I would take the architecture one step further

The implementation above has a limitation.

The Business Plugin is hardcoded into the SDK session.

For a proper COCE prototype, I would introduce dynamic capability discovery and activation.

This is where the architecture becomes significantly more interesting.

Dynamic plugin architecture

Instead of registering every business tool directly, expose two initial tools:

Tool 1: discover_business_capabilities

Input:

{
  "request": "Why did revenue decline in Switzerland?"
}


Output:

{
  "capabilities": [
    {
      "id": "revenue-performance-investigation",
      "description": "Investigates financial variance",
      "version": "1.0.0"
    }
  ]
}


Tool 2: activate_business_capability

Input:

{
  "capabilityId": "revenue-performance-investigation",
  "task": "Investigate Switzerland revenue decline"
}


The activation service:

Loads the capability manifest.
Resolves inherited business instructions.
Validates the caller's authorization.
Determines the required knowledge adapters.
Binds the permitted skills and tools.
Returns a capability activation package.
Two ways to execute the activated capability

Option A: Generic execution tool

Keep a stable tool named:

execute_business_capability

It accepts a capability ID and parameters.

The runtime dispatches execution to the appropriate plugin.

This is the simplest and most portable approach.

Option B: Dynamic tool registration

After activation, register the capability-specific tools with the live Copilot SDK session.

The SDK documents session.setTools() for replacing the client's tools during a session, although the feature is experimental and requires a compatible runtime.

For the initial MVP, I recommend Option A.

It avoids coupling your plugin activation architecture to experimental SDK behavior.

Later, Option B lets you demonstrate something closer to dynamic Business Plugin activation.

11. The critical missing piece: Planning inside the plugin

There is an important architectural question here.

Should the plugin execute a fixed procedure, or should it perform its own planning?

I recommend three levels of execution.

Level	Behavior	Example
Level 1: Atomic capability	Executes one operation	Retrieve policy documents
Level 2: Composite capability	Executes a predefined multi-source procedure	Investigate revenue decline
Level 3: Agentic capability	Uses its own planner to execute a domain-specific task	Perform a complete financial investigation

Start with Level 2.

It provides enough sophistication to demonstrate Business Plugin-style composition without introducing another nested agent.

Once that works, Level 3 becomes interesting.

For example, your revenue investigation plugin could contain its own specialized analytical agent.

But be careful: introducing an agent inside every plugin can lead to nested planning loops, increased latency, and difficult debugging.

I would only introduce a nested agent when the business procedure genuinely requires independent multi-step reasoning.

12. How I would build the MVP

I would use a Retail Business Intelligence Plugin, since it is easy to demonstrate and evaluate.

Capability 1: Revenue Investigation

Combines:

Wren AI for revenue metrics.
Azure AI Search for management commentary.
Business instructions for variance analysis.
Capability 2: Customer Performance Review

Combines:

Wren AI for customer revenue and order history.
Azure AI Search for customer reports and operational issues.
Business instructions for customer performance assessment.

Both capabilities share the same underlying knowledge adapters.

This is important because it demonstrates reuse.

Implementation milestones
Phase	Build	Acceptance criterion
1	Azure AI Search adapter	Retrieves relevant documents with source references
2	Wren AI adapter	Generates valid SQL against an approved semantic model
3	SQL execution adapter	Executes authorized, read-only queries
4	Business Plugin Runtime	Combines both sources into one evidence package
5	Copilot SDK integration	Agent plans and invokes plugin automatically
6	Capability Registry	Agent discovers capabilities dynamically
7	Evaluation	Correct answers, traceable evidence, controlled access

A focused MVP is achievable without building a complex enterprise control plane.

13. What would make the demonstration impressive?

I would not stop at showing a chatbot answering questions.

Build a simple Agent Execution Inspector.

For every user request, show:

Stage	What the UI displays
User request	Original business question
Agent planning	Proposed investigation steps
Capability discovery	Available and selected business capability
Plugin activation	Manifest, version, skills, and context sources
Knowledge execution	Azure AI Search retrieval and Wren SQL query
Evidence composition	Structured and unstructured results
Final answer	Business explanation with citations
Execution trace	Tool calls, timings, source IDs, and policy decisions

Use SDK events and application-level telemetry to display observable actions. Do not assume the SDK exposes the model's private internal reasoning.

The Copilot SDK also supports hooks around tool execution, which are useful for recording and controlling these operations.

This inspector would let you demonstrate the architectural principle visually:

A user asks a business question. An agent plans. It discovers and activates a reusable business capability. That capability assembles the required knowledge and skills. The agent uses the evidence to answer.

14. My strongest architectural recommendation

Sanjeev, I would structure the final solution around four interfaces.

Interface	Purpose
discoverCapabilities(request, identity)	Identify relevant authorized business capabilities
activateCapability(capabilityId, identity)	Resolve the capability contract and permitted dependencies
executeCapability(activationId, parameters)	Execute the business procedure and retrieve evidence
getExecutionTrace(activationId)	Inspect execution, sources, policy decisions, and results

The key is that the Copilot SDK should not know whether the capability uses Azure AI Search, Wren AI, PostgreSQL, or another knowledge source.

That implementation detail belongs to the plugin.

And the plugin should not need to know whether its consumer is Copilot SDK or LangGraph.

That is the architectural separation your COCE paper is trying to establish.

The final design decision

I would build this as:

GitHub Copilot SDK + Custom Business Plugin Runtime + Azure AI Search + Wren AI + PostgreSQL

With:

YAML-defined business capabilities.
Dynamic discovery and activation.
Composite business procedures.
Permission-aware knowledge retrieval.
Read-only, validated SQL execution.
Evidence-grounded response generation.
Observable execution traces.

This gives you a genuine Business Plugin simulator, not just a RAG agent with two tools.

And most importantly, it provides a concrete implementation of your central research hypothesis:

Business capabilities can be defined independently of agent harnesses and dynamically composed from reusable skills and existing enterprise knowledge sources.

The next thing I would build is a minimal end-to-end reference implementation with two capabilities and a live execution inspector, using synthetic retail data. That would make the architecture demonstrable, measurable, and ready to extend to more demanding enterprise scenarios.

-----

Further details -

Sanjeev, now we're getting to the real architecture question.

If we remove Microsoft IQ Business Plugins entirely, how would we build the same capabilities ourselves?

My answer: Build a Business Capability Runtime that sits between your LangGraph agents and enterprise knowledge systems.

This is much more than RAG. It combines a business capability registry, contextual knowledge, reusable skills, policy enforcement, and runtime activation.

The important insight is that Business Plugins package capabilities; something still needs to discover, activate, and execute those capabilities.

Let's design that complete system.

1. The architecture I would build

I would introduce a new logical component:

Business Intelligence Runtime (BIR)

This is our proposed architecture, not an existing Microsoft product.

It would have six components:

Component	Responsibility
Business Capability Registry	Stores available business capabilities and their metadata
Activation Engine	Determines which capabilities are relevant to a request
Context Resolver	Assembles relevant business knowledge and instructions
Skill Registry	Defines reusable procedures and executable tools
Policy Enforcement	Enforces authorization, source restrictions, and execution policies
Execution Adapter	Makes capabilities available to LangGraph and other agent frameworks

The separation between the registry and runtime is particularly important.

A capability definition should not need to know which agent framework consumes it.

2. How the runtime works

Imagine a user asks your LangGraph agent:

"Prepare a client onboarding briefing for Client ABC."

The execution sequence would be:

Request: LangGraph receives the user request and identity.
Discovery: The runtime identifies relevant business capabilities.
Authorization: The runtime filters capabilities the user may access.
Activation: The runtime selects the onboarding capability.
Context resolution: Relevant policies, definitions, and knowledge sources are resolved.
Skill binding: Available executable tools are mapped to the agent.
Execution: LangGraph invokes the necessary tools and performs the workflow.
Validation: Outputs are checked against business rules and available evidence.
Learning: Approved corrections or insights can be submitted to your IntelligenceOps knowledge lifecycle.

The last step should be governed and asynchronous, not an automatic write-back of every generated response.

3. What is a business capability technically?

I would represent it as a declarative specification.

For example:

apiVersion: intelligenceops/v1
kind: BusinessCapability

metadata:
  name: client-onboarding
  version: "1.0"
  owner: client-operations

spec:
  description: >
    Prepare client onboarding briefings
    using approved institutional knowledge.

  activation:
    intents:
      - prepare_client_onboarding
      - review_onboarding_requirements

  context:
    inherits:
      - banking/common
      - client-management/common

    sources:
      - id: onboarding-policies
        type: knowledge-index

      - id: client-relationships
        type: semantic-model

  skills:
    - retrieve_client_profile
    - retrieve_onboarding_policy
    - generate_onboarding_briefing

  policies:
    requireUserAuthorization: true
    requireCitations: true
    allowKnowledgeWriteback: false


This specification is not tied to LangGraph.

Another agent framework could consume the same capability.

That is the architectural benefit.

4. How LangGraph integrates

I would make the Business Intelligence Runtime available through an API, with an optional MCP interface.

For example:

Runtime operation	Purpose
discover_capabilities	Find relevant capabilities
activate_capability	Resolve and authorize a capability
get_context	Retrieve relevant business context
list_skills	Return permitted skills
execute_skill	Invoke an executable capability
submit_feedback	Submit corrections or improvement proposals

These are proposed interfaces that we would implement, not existing Microsoft IQ endpoints.

The LangGraph graph would then contain nodes for:

Capability discovery
Context activation
Agent reasoning
Tool execution
Output validation

LangGraph handles workflow state, branching, retries, and human approval.

Our runtime handles business capability resolution and governance.

5. The most important component: Context Resolver

This is where your IntelligenceOps work becomes central.

A simple RAG implementation retrieves documents.

A proper Context Resolver should assemble several kinds of context:

Context type	Example
Domain context	Client, account, relationship, product
Procedural context	Onboarding workflow and operating procedures
Policy context	KYC requirements and restrictions
Operational context	Current case status and permitted work information
Historical context	Approved prior decisions and learnings
External context	Relevant regulations and external intelligence

Each context item should carry:

Source and provenance
Version and effective date
Owner
Access classification
Retrieval timestamp
Confidence or verification status, where meaningful

The Context Resolver would combine these into a Context Package for the agent.

Crucially, it must distinguish authoritative source facts from derived insights.

6. How context inheritance works

This is a capability worth implementing explicitly.

For example, a client onboarding capability could inherit:

Banking → Client Management → Client Onboarding

At each level, context becomes more specific.

Level	Inherited context
Banking	General regulatory and information-handling requirements
Client Management	Client relationship terminology and shared procedures
Client Onboarding	Onboarding-specific instructions, policies, and tools

However, inheritance should not mean blindly concatenating prompts.

I would implement typed inheritance:

Definitions: Merge with explicit precedence.
Instructions: Combine only when compatible.
Permissions: Never broaden inherited permissions.
Knowledge sources: Select dynamically based on the request.
Policies: Apply mandatory constraints independently of model instructions.

That makes inheritance predictable and testable.

7. Recommended Microsoft technology stack

For your existing environment, I would use:

Layer	Recommended technology
Agent orchestration	LangGraph
Agent hosting	Azure Container Apps or AKS
Business capability registry	Azure SQL or Cosmos DB
Declarative definitions	YAML in Git
Runtime API	FastAPI
Tool interoperability	MCP
Enterprise API gateway	Azure API Management
Structured business intelligence	Fabric semantic models and ontologies
Document knowledge	Foundry IQ / Azure AI Search
Work knowledge	Work IQ, subject to supported access
Identity	Microsoft Entra ID
Secrets	Azure Key Vault
Observability	OpenTelemetry and Azure Monitor
Governance	Agent 365 where supported, plus application-level controls

This is a reference design. It does not imply that all Microsoft IQ sources expose identical retrieval or authorization interfaces.

8. What would make this architecture genuinely different from RAG?

Three things.

First: Business capabilities are first-class objects.

An agent discovers a capability rather than simply searching documents.

Second: Context and skills are activated together.

The agent receives not just relevant knowledge, but also the appropriate procedures and permitted tools.

Third: Business knowledge is independent of the agent implementation.

You could replace LangGraph with Microsoft Agent Framework without rewriting the business capability definitions.

You would still need a framework-specific execution adapter.

9. What I would build first

For your UBS-related architectural exploration, I would start with a deliberately narrow MVP.

Use case: Client onboarding briefing.

Implement just four components:

Capability Registry: One declarative onboarding capability.
Context Resolver: Two knowledge sources and inherited instructions.
Skill Registry: Two executable tools.
LangGraph Adapter: Discovery, activation, execution, and citations.

Then test five architectural properties:

Test	What we want to prove
Reusability	Two different agents can consume the same capability
Context inheritance	Shared definitions are consistently applied
Authorization	Unauthorized context is never returned
Grounding	Responses reference permitted authoritative sources
Versioning	Updating a capability does not require modifying agent code

For the first implementation, I would use synthetic client data and approved sample policies rather than production banking information.

10. My architectural recommendation

I would not recreate every feature of Business Plugins.

Instead, build the smallest independent runtime that gives you:

Discover → Authorize → Activate → Resolve Context → Bind Skills → Execute → Validate

This would fit naturally into your IntelligenceOps framework.

In fact, it suggests a useful distinction:

IntelligenceOps Control Plane: Curates, versions, governs, and publishes business capabilities.
IntelligenceOps Runtime Plane: Discovers, activates, and supplies capabilities to agents.
Agent Execution Plane: LangGraph or another framework executes the actual workflow.

The result is an architecture where institutional knowledge and business capabilities become reusable assets rather than being hardcoded into individual agents.

The key design decision I would make upfront: Keep the Business Intelligence Runtime independent of LangGraph, and expose it through a versioned API or MCP interface. That gives you the flexibility to serve LangGraph, Microsoft Agent Framework, and other agent runtimes without duplicating your institutional knowledge layer.