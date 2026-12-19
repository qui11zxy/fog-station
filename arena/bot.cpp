#include "station.hpp"
#include <fstream>
#include <random>
#include <algorithm>
#include <set>
using namespace std;
using station::Value;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    string line, order;
    Value layout;
    mt19937 rng;
    double offset=0;
    bool external=false;
    int last_day=0;
    set<int> suspects;
    while (getline(cin,line)) {
        auto msg=station::Reader(line).parse();
        const auto& v=msg["view"];
        const auto& me=v["self"];
        string type=msg["type"].text;
        int day=v["day"].integer();
        auto notes=[&](int d) {
            return "seat-"+to_string(me["seat"].integer())+"-day-"+to_string(d);
        };
        cout<<"{\"id\":"<<msg["id"].integer();
        if (type=="turn") {
            if (v.has("map")) {
                layout=v["map"];
                rng.seed(static_cast<unsigned>(msg["seed"].number));
                offset=uniform_real_distribution<double>(0,6.283185307)(rng);
                external=msg["mode"].text=="external";
            }
            if (day!=last_day) {
                last_day=day;
                if (external && day>1) {
                    ifstream file(notes(day-1)+".in");
                    string next;
                    if (getline(file,next) && !next.empty() &&
                        count_if(next.begin(),next.end(),[](unsigned char c){return (c&192)!=128;})<=256)
                        order=next;
                }
            }
            if (v.has("hit_sources"))
                for (auto& h:v["hit_sources"].array) suspects.insert(h["attacker_seat"].integer());
            for (auto& h:v["events"].array)
                if (h.has("attacker_seat")) suspects.insert(h["attacker_seat"].integer());
            double angle=offset+me["seat"].integer()*2+v["tick"].integer()/32*1.7;
            double x=cos(angle), y=sin(angle);
            bool attack=false;
            if (order=="hold" || order==u8"驻守") x=y=0;
            else if (v["phase"].text=="night" && !v["contacts"].array.empty()) {
                auto& pos=v["contacts"][0]["position"];
                x=pos[0].number-me["position"][0].number;
                y=pos[1].number-me["position"][1].number;
                double d=hypot(x,y);
                bool chase=me["role"].text=="killer" && order!="avoid" && order!=u8"避战";
                double scale=(chase ? 1 : -1)/max(.001,d);
                x*=scale; y*=scale;
                attack=chase && d<=me["attack_range"].number && !me.has("attack_cooldown_ticks");
            }
            cout<<",\"actions\":[";
            if (me["alive"].number) {
                cout<<"{\"type\":\"move\",\"move\":["<<x<<','<<y<<"]}";
                if (attack) cout<<",{\"type\":\"attack\",\"look\":["<<x<<','<<y<<"]}";
            }
            cout<<"]";
        } else if (type=="report") {
            if (external) {
                ofstream file(notes(day)+".out");
                file<<me["role"].text<<" HP="<<me["hp"].integer()<<" "<<me["location"].text;
            }
        } else if (type=="vote") {
            int target=0;
            for (auto& t:v["meeting"]["eligible"].array)
                if (suspects.count(t.integer())) {target=t.integer();break;}
            cout<<",\"vote\":"<<target;
        }
        cout<<"}"<<endl;
        if (type=="end") break;
    }
}
