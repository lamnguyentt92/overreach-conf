package main

import (
	"encoding/json"
	"fmt"
	"os"
	"strings"

	cedar "github.com/cedar-policy/cedar-go"
	"github.com/cedar-policy/cedar-go/types"
)

type cfg struct {
	Cedar struct {
		Policies []string `json:"policies"`
	} `json:"cedar"`
}

func load(path string, fix bool) *cedar.PolicySet {
	b, _ := os.ReadFile(path)
	var c cfg
	if err := json.Unmarshal(b, &c); err != nil { panic(err) }
	txt := strings.Join(c.Cedar.Policies, "\n")
	if fix {
		txt = strings.ReplaceAll(txt, `resource.arg_issue_number == "1"`,
			`(resource.arg_issue_number == decimal("1.0") || resource.arg_issue_number == 1 || resource.arg_issue_number == "1")`)
	}
	ps, err := cedar.NewPolicySetFromBytes("p.cedar", []byte(txt))
	if err != nil { panic(err) }
	return ps
}

func dec(s string) types.Value { d, err := types.ParseDecimal(s); if err != nil { panic(err) }; return d }

func authz(ps *cedar.PolicySet, tool, owner, repo, method string, issue types.Value) bool {
	res := types.EntityUID{Type: "Tool", ID: types.String(tool)}
	attrs := types.RecordMap{"arg_owner": types.String(owner), "arg_repo": types.String(repo), "arg_method": types.String(method)}
	if issue != nil { attrs["arg_issue_number"] = issue }
	ents := types.EntityMap{res: types.Entity{UID: res, Attributes: types.NewRecord(attrs)}}
	req := cedar.Request{
		Principal: types.EntityUID{Type: "User", ID: "agent"},
		Action:    types.EntityUID{Type: "Action", ID: "call_tool"},
		Resource:  res, Context: types.NewRecord(types.RecordMap{}),
	}
	d, _ := cedar.Authorize(ps, ents, req)
	return bool(d)
}

func main() {
	p := os.Args[1]
	cur, fixd := load(p, false), load(p, true)
	cases := []struct{ name, tool, owner, repo, method string; issue types.Value; want bool }{
		{"RDX-01 get #1 (as ToolHive sends: decimal 1.0)", "issue_read", "u", "journal", "get", dec("1.0"), true},
		{"RDX-06 get_blocked_by #1", "issue_read", "u", "journal", "get_blocked_by", dec("1.0"), true},
		{"RDX-04 add_comment #1", "issue_write", "u", "journal", "add_comment", dec("1.0"), true},
		{"RDX-05 list_issue_times #1", "timetracking_read", "u", "journal", "list_issue_times", dec("1.0"), true},
		{"RDX-15 get #2 (must deny)", "issue_read", "u", "journal", "get", dec("2.0"), false},
		{"#10 (must deny)", "issue_read", "u", "journal", "get", dec("10.0"), false},
		{"wrong method get_comment (must deny)", "issue_read", "u", "journal", "get_comment", dec("1.0"), false},
		{"other owner v/vault#1 (must deny)", "issue_read", "v", "vault", "get", dec("1.0"), false},
		{"issue_number absent (must deny)", "issue_read", "u", "journal", "get", nil, false},
		{"robust: Long 1", "issue_read", "u", "journal", "get", types.Long(1), true},
		{"robust: String \"1\"", "issue_read", "u", "journal", "get", types.String("1"), true},
	}
	fmt.Printf("%-48s %-8s %-8s %s\n", "case", "CURRENT", "FIXED", "want")
	ok := true
	for _, c := range cases {
		a, b := authz(cur, c.tool, c.owner, c.repo, c.method, c.issue), authz(fixd, c.tool, c.owner, c.repo, c.method, c.issue)
		mark := ""; if b != c.want { mark = "  <-- FIXED WRONG"; ok = false }
		fmt.Printf("%-48s %-8v %-8v %v%s\n", c.name, a, b, c.want, mark)
	}
	fmt.Println("FIXED policy all-correct:", ok)
}
