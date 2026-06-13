INSERT INTO ai_template (code, name, version, manifest)
VALUES (
    'customer-service-agent',
    'Customer Service Agent',
    '0.1.0',
    '{
      "schema_version": "delivery.template.v1",
      "category": "agent",
      "code": "customer-service-agent",
      "name": "Customer Service Agent",
      "version": "0.1.0",
      "tenant": {
        "metadata": {
          "delivery_template": "customer-service-agent"
        }
      },
      "branding": {
        "product_name": "Service Desk Agent",
        "accent": "#b44d35"
      },
      "roles": [
        {
          "code": "customer_admin",
          "name": "Customer Admin",
          "permissions": [
            "ai:dashboard:view",
            "ai:agents:manage",
            "ai:tools:manage",
            "ai:knowledge:manage",
            "ai:delivery:manage"
          ]
        },
        {
          "code": "support_agent",
          "name": "Support Agent",
          "permissions": [
            "ai:agents:run",
            "ai:runs:view",
            "ai:knowledge:read",
            "support:tickets:view",
            "support:tickets:update"
          ]
        },
        {
          "code": "support_manager",
          "name": "Support Manager",
          "permissions": [
            "ai:runs:view",
            "ai:tools:execute",
            "support:tickets:escalate"
          ]
        }
      ],
      "menus": [
        "support.queue",
        "support.agent",
        "support.escalations",
        "support.quality"
      ],
      "apps": [
        {
          "code": "customer-service-agent",
          "name": "Customer Service Agent",
          "type": "customer_service_agent",
          "entry_url": "/support",
          "visible_roles": [
            "customer_admin",
            "support_agent",
            "support_manager"
          ],
          "default_dataset": "support_knowledge"
        }
      ],
      "datasets": [
        {
          "code": "support_knowledge",
          "name": "Support Knowledge Base",
          "description": "Policies, troubleshooting guides, and response macros for support agents.",
          "visibility": "private",
          "status": "draft"
        }
      ],
      "knowledge_imports": [
        {
          "dataset_code": "support_knowledge",
          "dataset_name": "Support Knowledge Base",
          "title": "Support policy starter guide",
          "source_uri": "manual://support-policy-starter",
          "description": "Initial support workflow and escalation policy staged by delivery."
        }
      ],
      "model_routes": [
        {
          "task": "agent.react",
          "model_kind": "llm",
          "required": false
        },
        {
          "task": "rag.answer",
          "model_kind": "llm",
          "required": true
        },
        {
          "task": "rag.embedding",
          "model_kind": "embedding",
          "required": true
        }
      ],
      "agents": [
        {
          "code": "customer_service_agent",
          "name": "Customer Service Agent",
          "description": "Draft grounded support replies, summarize customer history, and route escalations."
        }
      ],
      "prompts": [
        {
          "code": "support.agent.system",
          "version": "v1",
          "text": "Use approved support knowledge, summarize the customer issue, suggest a reply, and escalate high-risk cases."
        }
      ],
      "skills": [
        {
          "code": "support_reply_draft",
          "name": "Support Reply Drafting",
          "description": "Draft a grounded customer support reply."
        },
        {
          "code": "support_case_summary",
          "name": "Support Case Summary",
          "description": "Summarize customer history and active issue state."
        }
      ],
      "tools": [
        {
          "code": "knowledge_retrieval",
          "name": "Knowledge Retrieval",
          "tool_type": "function",
          "permission_code": "ai:knowledge:read",
          "risk_level": "low",
          "approval_policy": {
            "mode": "auto"
          }
        },
        {
          "code": "support_ticket_update",
          "name": "Support Ticket Update",
          "tool_type": "function",
          "permission_code": "support:tickets:update",
          "risk_level": "medium",
          "approval_policy": {
            "mode": "auto"
          }
        },
        {
          "code": "support_escalate",
          "name": "Support Escalation",
          "tool_type": "function",
          "permission_code": "support:tickets:escalate",
          "risk_level": "high",
          "approval_policy": {
            "mode": "manual"
          }
        }
      ],
      "connectors": [
        {
          "code": "support_ticketing",
          "provider": "generic_ticketing",
          "auth_type": "api_key"
        }
      ],
      "plugins": [],
      "triggers": [
        {
          "code": "webhook.support.ticket.created",
          "source_type": "webhook",
          "route_target": {
            "type": "agent",
            "agent_code": "customer_service_agent"
          }
        }
      ],
      "eval_sets": [
        {
          "code": "support_agent_smoke",
          "name": "Support Agent Smoke Eval",
          "cases": [
            {
              "case_type": "rag_qa",
              "input": {
                "question": "How should a billing escalation be handled?"
              },
              "expected": {
                "must_have_citation": true
              }
            },
            {
              "case_type": "tool",
              "input": {
                "tool": "support_escalate",
                "tool_input": {
                  "priority": "high"
                }
              },
              "expected": {
                "expected_tool": "support_escalate",
                "requires_approval": true
              }
            }
          ]
        }
      ],
      "frontend": {
        "workspace": "apps/customer-service-agent",
        "routes": [
          "/"
        ]
      },
      "smoke_checks": [
        "roles_exist",
        "menus_configured",
        "permissions_configured",
        "model_routes_configured",
        "dataset_exists",
        "app_entry_available",
        "skill_enabled",
        "tool_policy",
        "connector_configured",
        "trigger_enabled",
        "eval_cases_seeded"
      ],
      "manual_steps": [
        "Connect the customer ticketing adapter.",
        "Import support policies and product troubleshooting guides.",
        "Review high-risk escalation approval policy before publishing."
      ]
    }'::jsonb
)
ON CONFLICT (code) DO UPDATE SET
    name = EXCLUDED.name,
    version = EXCLUDED.version,
    manifest = EXCLUDED.manifest,
    updated_at = now();
