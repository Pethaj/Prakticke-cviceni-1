#!/usr/bin/env python3
"""
GitHub Report Agent
Agent s přehledem GitHub repozitářů, GPT-4o LLM a generováním PDF reportů.
"""

import os
import sys
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
import json
from dotenv import load_dotenv
from github import Github
from langchain_openai import ChatOpenAI
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont


# Načtení proměnných prostředí
load_dotenv()

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

if not GITHUB_TOKEN or not OPENROUTER_API_KEY:
    print("CHYBA: Nastavte GITHUB_TOKEN a OPENROUTER_API_KEY v souboru .env")
    sys.exit(1)


class GitHubReportAgent:
    """Agent pro generování reportů z GitHub aktivity."""
    
    def __init__(self):
        """Inicializace agenta."""
        self.github = Github(GITHUB_TOKEN)
        self.llm = ChatOpenAI(
            model="mistralai/mistral-small-creative",
            openai_api_key=OPENROUTER_API_KEY,
            openai_api_base="https://openrouter.ai/api/v1",
            temperature=0.7,
            max_tokens=4000,
        )
        self.user = self.github.get_user()
        self.tools = [
            {
                "type": "function",
                "function": {
                    "name": "get_repositories",
                    "description": "Získá seznam všech repozitářů uživatele (vlastních i těch, kde je spolupracovníkem)",
                    "parameters": {
                        "type": "object",
                        "properties": {},
                        "required": []
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "get_commits_in_period",
                    "description": "Získá seznam commitů v daném časovém období",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "start_date": {
                                "type": "string",
                                "description": "Datum začátku ve formátu YYYY-MM-DD"
                            },
                            "end_date": {
                                "type": "string",
                                "description": "Datum konce ve formátu YYYY-MM-DD"
                            }
                        },
                        "required": ["start_date", "end_date"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "get_pull_requests_in_period",
                    "description": "Získá seznam pull requestů v daném časovém období",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "start_date": {
                                "type": "string",
                                "description": "Datum začátku ve formátu YYYY-MM-DD"
                            },
                            "end_date": {
                                "type": "string",
                                "description": "Datum konce ve formátu YYYY-MM-DD"
                            }
                        },
                        "required": ["start_date", "end_date"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "get_issues_in_period",
                    "description": "Získá seznam issues vytvořených nebo upravených v daném časovém období",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "start_date": {
                                "type": "string",
                                "description": "Datum začátku ve formátu YYYY-MM-DD"
                            },
                            "end_date": {
                                "type": "string",
                                "description": "Datum konce ve formátu YYYY-MM-DD"
                            }
                        },
                        "required": ["start_date", "end_date"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "generate_pdf_report",
                    "description": "Vygeneruje PDF report z poskytnutých dat",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "report_content": {
                                "type": "string",
                                "description": "Obsah reportu ve formátu markdown nebo prostý text"
                            },
                            "filename": {
                                "type": "string",
                                "description": "Název výstupního PDF souboru (bez přípony)"
                            }
                        },
                        "required": ["report_content", "filename"]
                    }
                }
            }
        ]
        
    def get_repositories(self) -> List[Dict[str, Any]]:
        """Získá seznam všech repozitářů."""
        repos = []
        try:
            for repo in self.user.get_repos():
                repos.append({
                    "name": repo.name,
                    "full_name": repo.full_name,
                    "description": repo.description,
                    "language": repo.language,
                    "created_at": repo.created_at.isoformat(),
                    "updated_at": repo.updated_at.isoformat(),
                    "private": repo.private,
                    "url": repo.html_url
                })
        except Exception as e:
            return {"error": str(e)}
        
        return repos
    
    def get_commits_in_period(self, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """Získá commity v daném období."""
        commits_data = []
        try:
            start = datetime.strptime(start_date, "%Y-%m-%d")
            end = datetime.strptime(end_date, "%Y-%m-%d")
            
            for repo in self.user.get_repos():
                try:
                    commits = repo.get_commits(author=self.user, since=start, until=end)
                    for commit in commits:
                        commits_data.append({
                            "repository": repo.full_name,
                            "sha": commit.sha[:7],
                            "message": commit.commit.message,
                            "date": commit.commit.author.date.isoformat(),
                            "url": commit.html_url,
                            "additions": commit.stats.additions if commit.stats else 0,
                            "deletions": commit.stats.deletions if commit.stats else 0,
                        })
                except Exception as e:
                    continue
        except Exception as e:
            return {"error": str(e)}
        
        return commits_data
    
    def get_pull_requests_in_period(self, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """Získá pull requesty v daném období."""
        prs_data = []
        try:
            start = datetime.strptime(start_date, "%Y-%m-%d")
            end = datetime.strptime(end_date, "%Y-%m-%d")
            
            for repo in self.user.get_repos():
                try:
                    pulls = repo.get_pulls(state='all', sort='created')
                    for pr in pulls:
                        if pr.created_at >= start and pr.created_at <= end:
                            prs_data.append({
                                "repository": repo.full_name,
                                "number": pr.number,
                                "title": pr.title,
                                "state": pr.state,
                                "created_at": pr.created_at.isoformat(),
                                "merged": pr.merged,
                                "url": pr.html_url
                            })
                except Exception as e:
                    continue
        except Exception as e:
            return {"error": str(e)}
        
        return prs_data
    
    def get_issues_in_period(self, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """Získá issues v daném období."""
        issues_data = []
        try:
            start = datetime.strptime(start_date, "%Y-%m-%d")
            end = datetime.strptime(end_date, "%Y-%m-%d")
            
            for repo in self.user.get_repos():
                try:
                    issues = repo.get_issues(state='all', since=start)
                    for issue in issues:
                        if issue.created_at <= end and not issue.pull_request:
                            issues_data.append({
                                "repository": repo.full_name,
                                "number": issue.number,
                                "title": issue.title,
                                "state": issue.state,
                                "created_at": issue.created_at.isoformat(),
                                "url": issue.html_url
                            })
                except Exception as e:
                    continue
        except Exception as e:
            return {"error": str(e)}
        
        return issues_data
    
    def generate_pdf_report(self, report_content: str, filename: str) -> str:
        """Vygeneruje PDF report."""
        try:
            pdf_filename = f"{filename}.pdf"
            doc = SimpleDocTemplate(pdf_filename, pagesize=A4,
                                   rightMargin=2*cm, leftMargin=2*cm,
                                   topMargin=2*cm, bottomMargin=2*cm)
            
            styles = getSampleStyleSheet()
            story = []
            
            # Nadpis
            title_style = ParagraphStyle(
                'CustomTitle',
                parent=styles['Heading1'],
                fontSize=24,
                textColor=colors.HexColor('#1a1a1a'),
                spaceAfter=30,
                alignment=1  # CENTER
            )
            
            story.append(Paragraph("GitHub Activity Report", title_style))
            story.append(Spacer(1, 20))
            
            # Obsah reportu
            for line in report_content.split('\n'):
                if line.strip():
                    if line.startswith('# '):
                        story.append(Paragraph(line[2:], styles['Heading1']))
                    elif line.startswith('## '):
                        story.append(Paragraph(line[3:], styles['Heading2']))
                    elif line.startswith('### '):
                        story.append(Paragraph(line[4:], styles['Heading3']))
                    else:
                        story.append(Paragraph(line, styles['BodyText']))
                    story.append(Spacer(1, 12))
            
            doc.build(story)
            return f"PDF report vygenerován: {pdf_filename}"
        except Exception as e:
            return f"Chyba při generování PDF: {str(e)}"
    
    def execute_tool(self, tool_name: str, tool_args: Dict[str, Any]) -> Any:
        """Provede nástroj podle jména."""
        if tool_name == "get_repositories":
            return self.get_repositories()
        elif tool_name == "get_commits_in_period":
            return self.get_commits_in_period(
                tool_args["start_date"],
                tool_args["end_date"]
            )
        elif tool_name == "get_pull_requests_in_period":
            return self.get_pull_requests_in_period(
                tool_args["start_date"],
                tool_args["end_date"]
            )
        elif tool_name == "get_issues_in_period":
            return self.get_issues_in_period(
                tool_args["start_date"],
                tool_args["end_date"]
            )
        elif tool_name == "generate_pdf_report":
            return self.generate_pdf_report(
                tool_args["report_content"],
                tool_args["filename"]
            )
        else:
            return f"Neznámý nástroj: {tool_name}"
    
    def chat(self, user_message: str) -> str:
        """Hlavní chat funkce s Gemini Flash přes OpenRouter."""
        from langchain_core.messages import HumanMessage, SystemMessage, AIMessage, ToolMessage
        
        # Získání aktuálního data
        today = datetime.now()
        current_date = today.strftime("%Y-%m-%d")
        current_month = today.strftime("%B %Y")  # např. "February 2026"
        current_year = today.year
        
        messages = [
            SystemMessage(content=f"""Jsi GitHub Report Agent - asistent, který pomáhá uživatelům analyzovat jejich GitHub aktivitu.

DNEŠNÍ DATUM: {current_date} (aktuální měsíc: {current_month})

Máš přístup k následujícím nástrojům:
- get_repositories: Získá seznam všech repozitářů
- get_commits_in_period: Získá commity v daném období
- get_pull_requests_in_period: Získá pull requesty v daném období
- get_issues_in_period: Získá issues v daném období
- generate_pdf_report: Vygeneruje PDF report

Když uživatel požádá o report za určité období, postupuj takto:
1. Zjisti přesné datum začátku a konce období
   - Příklad: "leden 2026" = 2026-01-01 až 2026-01-31
   - Příklad: "tento měsíc" = začátek a konec aktuálního měsíce
   - Příklad: "minulý měsíc" = začátek a konec předchozího měsíce
2. Použij nástroje k získání dat (commits, PRs, issues)
3. Analyzuj data a vytvoř přehledný report
4. Vygeneruj PDF s reportem (pokud uživatel požádá o report)

DŮLEŽITÉ: Vždy používej správný rok ({current_year}) pokud uživatel nespecifikuje jiný.

Odpovídej v češtině a buď konkrétní a užitečný."""),
            HumanMessage(content=user_message)
        ]
        
        # Vytvoření LLM s nástroji
        llm_with_tools = self.llm.bind_tools(
            [
                {
                    "type": "function",
                    "function": tool["function"]
                }
                for tool in self.tools
            ]
        )
        
        max_iterations = 10
        iteration = 0
        
        while iteration < max_iterations:
            iteration += 1
            
            response = llm_with_tools.invoke(messages)
            messages.append(response)
            
            # Pokud LLM nevolá nástroje, vrátíme odpověď
            if not hasattr(response, "tool_calls") or not response.tool_calls:
                return response.content
            
            # Provedení nástrojů
            for tool_call in response.tool_calls:
                tool_name = tool_call["name"]
                tool_args = tool_call["args"]
                
                print(f"\n🔧 Provádím: {tool_name}")
                print(f"   Parametry: {tool_args}")
                
                result = self.execute_tool(tool_name, tool_args)
                
                messages.append(
                    ToolMessage(
                        content=json.dumps(result, ensure_ascii=False),
                        tool_call_id=tool_call["id"]
                    )
                )
        
        return "Dosažen maximální počet iterací."


def main():
    """Hlavní funkce pro spuštění agenta."""
    print("=" * 60)
    print("🤖 GitHub Report Agent")
    print("=" * 60)
    print(f"Model: Mistral Small Creative (OpenRouter)")
    print(f"Uživatel: {Github(GITHUB_TOKEN).get_user().login}")
    print("=" * 60)
    print("\nPříklady příkazů:")
    print("- 'Překontroluj co vše jsem dělal za měsíc leden'")
    print("- 'Ukaž mi všechny moje repozitáře'")
    print("- 'Vygeneruj report za únor 2026'")
    print("- 'Kolik commitů jsem udělal v lednu?'")
    print("\nNapište 'exit' nebo 'quit' pro ukončení.\n")
    
    agent = GitHubReportAgent()
    
    while True:
        try:
            user_input = input("\n👤 Váš příkaz: ").strip()
            
            if not user_input:
                continue
            
            if user_input.lower() in ['exit', 'quit', 'konec']:
                print("\n👋 Nashledanou!")
                break
            
            print("\n🤔 Zpracovávám...")
            response = agent.chat(user_input)
            print(f"\n🤖 Agent: {response}")
            
        except KeyboardInterrupt:
            print("\n\n👋 Nashledanou!")
            break
        except Exception as e:
            print(f"\n❌ Chyba: {str(e)}")


if __name__ == "__main__":
    main()
