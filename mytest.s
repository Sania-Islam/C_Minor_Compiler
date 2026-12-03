.text
.balign 16
.globl sq
sq:
	endbr64
	movl %edi, %eax
	imull %edi, %eax
	ret
.type sq, @function
.size sq, .-sq
/* end function sq */

.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	pushq %rbx
	pushq %r12
	movl $0, %ebx
	movl $1, %r12d
.p2align 4
.Lbb4:
	cmpl $4, %r12d
	jg .Lbb6
	movl %r12d, %edi
	callq sq
	addl %eax, %ebx
	addl $1, %r12d
	jmp .Lbb4
.Lbb6:
	movl %ebx, %eax
	popq %r12
	popq %rbx
	leave
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
