#pragma once
// Minimal read-only JSON for referee-generated UTF-8 messages, C++17.
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>
#include <vector>

namespace station {
struct Value {
    std::map<std::string,Value> fields;
    std::vector<Value> array;
    std::string text;
    double number = 0;
    bool has(const std::string& key) const { return fields.count(key) != 0; }
    const Value& operator[](const std::string& key) const { return fields.at(key); }
    const Value& operator[](size_t i) const { return array.at(i); }
    int integer() const { return static_cast<int>(number); }
};

inline std::string quote(const std::string& s) {
    std::string out="\"";
    const char* digits="0123456789abcdef";
    for (unsigned char c:s) {
        if (c<32) {
            out+="\\u00";
            out+=digits[c>>4];
            out+=digits[c&15];
        } else {
            if (c=='"' || c=='\\') out+='\\';
            out+=c;
        }
    }
    return out+'"';
}

class Reader {
    const char* p;
    void spaces() { while (*p && *p<=' ') ++p; }
    bool take(char c) { spaces(); if (*p!=c) return false; ++p; return true; }
    void expect(char c) { if (!take(c)) throw std::runtime_error("JSON syntax"); }
    int hex4() {
        int n=0;
        for (int i=0;i<4;++i) {
            char c=*p++;
            if (c>='0' && c<='9') n=n*16+c-'0';
            else if ((c|32)>='a' && (c|32)<='f') n=n*16+(c|32)-'a'+10;
            else throw std::runtime_error("JSON escape");
        }
        return n;
    }
    std::string string() {
        expect('"');
        std::string s;
        while (*p && *p!='"') {
            char c=*p++;
            if (c!='\\') { s+=c; continue; }
            if (!*p) throw std::runtime_error("JSON escape");
            c=*p++;
            if (c!='u') {
                const auto i=std::string("bfnrt").find(c);
                s+=i==std::string::npos ? c : "\b\f\n\r\t"[i];
                continue;
            }
            int u=hex4();
            if (u>=0xd800 && u<=0xdbff) {
                expect('\\'); expect('u');
                u=0x10000+((u-0xd800)<<10)+(hex4()-0xdc00);
            }
            if (u<128) s+=char(u);
            else {
                int bits=u<2048 ? 6 : u<65536 ? 12 : 18;
                s+=char((bits==6 ? 192 : bits==12 ? 224 : 240)|(u>>bits));
                for (bits-=6;bits>=0;bits-=6) s+=char(128|((u>>bits)&63));
            }
        }
        expect('"');
        return s;
    }
public:
    explicit Reader(const std::string& s):p(s.c_str()) {}
    Value parse() {
        Value v;
        if (take('{')) {
            if (!take('}')) {
                do {
                    auto key=string(); expect(':');
                    v.fields.emplace(key,parse());
                } while (take(','));
                expect('}');
            }
        } else if (take('[')) {
            if (!take(']')) {
                do { v.array.push_back(parse()); } while (take(','));
                expect(']');
            }
        } else if (*p=='"') v.text=string();
        else if (*p=='t' || *p=='f' || *p=='n') {
            v.number=*p=='t';
            while (*p>='a' && *p<='z') ++p;
        } else {
            char* end=nullptr;
            v.number=std::strtod(p,&end);
            if (end==p) throw std::runtime_error("JSON number");
            p=end;
        }
        return v;
    }
};
} // namespace station
